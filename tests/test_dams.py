"""Unit tests for the dam parameter pipeline."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from netCDF4 import Dataset

from vic_parameter.dams.inputs import snap_to_grid
from vic_parameter.dams.selection import (
    TIERS_V1,
    coerce_numeric,
    merge_records_per_cell,
    quality_number,
    resolve_build_year,
    select_records,
    split_local_global,
)
from vic_parameter.dams.service import (
    build_downstream_index,
    mean_discharge,
    trace_service_network,
)
from vic_parameter.dams.writer import DamParameterWriter, clamp_years


class TestQualityNumber:
    def test_leading_digit_is_taken(self):
        assert quality_number("3: Fair") == 3

    def test_missing_digit_is_nan(self):
        assert np.isnan(quality_number("unknown"))


class TestResolveBuildYear:
    def test_first_plausible_column_wins(self):
        frame = pd.DataFrame({"YEAR_DAM": [1975.0], "ALT_YEAR": [1990.0]})
        assert resolve_build_year(frame).iloc[0] == 1975

    def test_falls_through_to_the_next_column(self):
        frame = pd.DataFrame({"YEAR_DAM": [np.nan], "ALT_YEAR": [1990.0]})
        assert resolve_build_year(frame).iloc[0] == 1990

    @pytest.mark.parametrize("sentinel", [-99.0, 0.0, 3000.0])
    def test_implausible_years_are_treated_as_unknown(self, sentinel):
        frame = pd.DataFrame({"YEAR_DAM": [sentinel]})
        assert np.isnan(resolve_build_year(frame).iloc[0])


def _records(**overrides) -> pd.DataFrame:
    base = {
        "QUALITY": ["2: Good"],
        "INSTREAM": ["Instream"],
        "CAP_MCM": [800.0],
        "DOR_PC": [50.0],
        "MODEL_AREA_FRAC": [1.0],
        "MODEL_CATCH_FRAC": [1.2],
        "MODEL_LONG_DD": [10.0],
        "MODEL_LAT_DD": [20.0],
        "CATCH_SKM": [5000.0],
        "YEAR_DAM": [1970.0],
        "USE_IRRI": ["Main"],
        "USE_SUPP": [""],
    }
    base.update({key: [value] for key, value in overrides.items()})
    return coerce_numeric(pd.DataFrame(base))


class TestSelectRecords:
    def test_a_qualifying_record_survives(self):
        assert len(select_records(_records(), TIERS_V1["T1_core"])) == 1

    def test_offstream_reservoirs_are_dropped(self):
        assert len(select_records(_records(INSTREAM="Offstream"), TIERS_V1["T1_core"])) == 0

    def test_capacity_below_the_tier_threshold_is_dropped(self):
        assert len(select_records(_records(CAP_MCM=100.0), TIERS_V1["T1_core"])) == 0

    def test_the_same_record_survives_a_looser_tier(self):
        assert len(select_records(_records(CAP_MCM=100.0), TIERS_V1["T2_standard"])) == 1

    def test_low_regulation_is_dropped(self):
        assert len(select_records(_records(DOR_PC=1.0), TIERS_V1["T1_core"])) == 0

    def test_missing_regulation_is_treated_as_below_threshold(self):
        assert len(select_records(_records(DOR_PC=-99.0), TIERS_V1["T1_core"])) == 0

    def test_quality_beyond_the_tier_is_dropped(self):
        assert len(select_records(_records(QUALITY="4: Poor"), TIERS_V1["T1_core"])) == 0

    def test_records_outside_the_domain_mask_are_dropped(self):
        assert len(select_records(_records(), TIERS_V1["T1_core"], in_mask=np.array([False]))) == 0

    def test_match_max_is_opt_in(self):
        record = _records(MODEL_CATCH_FRAC=40.0)
        assert len(select_records(record, TIERS_V1["T1_core"])) == 1
        assert len(select_records(record, TIERS_V1["T1_core"], match_max=5.0)) == 0


class TestTierNesting:
    def test_capacity_thresholds_are_strictly_decreasing(self):
        thresholds = [TIERS_V1[name].cap_min for name in
                      ("T1_core", "T2_standard", "T3_extended", "T4_dense")]
        assert thresholds == sorted(thresholds, reverse=True)

    def test_every_tier_holds_the_regulation_criterion_fixed(self):
        assert {tier.dor_min for tier in TIERS_V1.values()} == {10.0}


class TestMergeRecordsPerCell:
    def _two_in_one_cell(self) -> pd.DataFrame:
        return coerce_numeric(pd.DataFrame({
            "MODEL_LONG_DD": [10.0, 10.0],
            "MODEL_LAT_DD": [20.0, 20.0],
            "CAP_MCM": [100.0, 300.0],
            "MODEL_AREA_FRAC": [0.7, 0.8],
            "MODEL_CATCH_FRAC": [3.0, 1.5],
            "CATCH_SKM": [100.0, 900.0],
            "DOR_PC": [20.0, 60.0],
            "YEAR_DAM": [1980.0, 1960.0],
            "USE_IRRI": ["", "Main"],
            "USE_SUPP": ["", ""],
        }))

    def test_co_located_records_collapse_to_one_row(self):
        merged = merge_records_per_cell(self._two_in_one_cell())
        assert len(merged) == 1
        assert merged["NDAM_MERGED"].iloc[0] == 2

    def test_capacity_is_summed(self):
        assert merge_records_per_cell(self._two_in_one_cell())["CAP_MCM"].iloc[0] == 400.0

    def test_area_fraction_is_summed_then_capped_at_one(self):
        assert merge_records_per_cell(self._two_in_one_cell())["MODEL_AREA_FRAC"].iloc[0] == 1.0

    def test_the_cell_is_regulated_from_the_earliest_year(self):
        assert merge_records_per_cell(self._two_in_one_cell())["YEAR"].iloc[0] == 1960

    def test_use_flags_become_presence_indicators(self):
        merged = merge_records_per_cell(self._two_in_one_cell())
        assert merged["USE_IRRI"].iloc[0] == 1
        assert merged["USE_SUPP"].iloc[0] == 0

    def test_best_snapping_match_is_kept(self):
        assert merge_records_per_cell(self._two_in_one_cell())["MODEL_CATCH_FRAC"].iloc[0] == 1.5


class TestSplitLocalGlobal:
    def test_the_split_is_on_the_area_fraction(self):
        frame = pd.DataFrame({"MODEL_AREA_FRAC": [0.4, 1.0, 2.0]})
        local, global_ = split_local_global(frame)
        assert len(local) == 1
        assert len(global_) == 2


class TestClampYears:
    def test_unknown_years_take_the_default(self):
        assert clamp_years(np.array([np.nan]), default=0)[0] == 0

    def test_a_negative_sentinel_never_reaches_the_file(self):
        # -1 would become 65535 in the plugin's unsigned short and disable the dam
        assert clamp_years(np.array([-1.0]))[0] == 0

    def test_a_real_year_is_preserved(self):
        assert clamp_years(np.array([1975.0]))[0] == 1975


class TestBuildDownstreamIndex:
    def _grid(self):
        mask = np.ones((1, 3), dtype=bool)
        cell_id = np.array([[1.0, 2.0, 3.0]])
        downstream = np.array([[2.0, 3.0, np.nan]])
        return downstream, cell_id, mask

    def test_ids_outside_the_mask_are_blanked(self):
        downstream, cell_id, mask = self._grid()
        mask[0, 0] = False
        id_grid, _ = build_downstream_index(downstream, cell_id, mask)
        assert id_grid[0, 0] == -1

    def test_downstream_ids_resolve_to_flat_indices(self):
        downstream, cell_id, mask = self._grid()
        _, next_flat = build_downstream_index(downstream, cell_id, mask)
        assert next_flat[0, 0] == 1
        assert next_flat[0, 1] == 2

    def test_a_sink_has_no_downstream_cell(self):
        downstream, cell_id, mask = self._grid()
        _, next_flat = build_downstream_index(downstream, cell_id, mask)
        assert next_flat[0, 2] == -1


class TestTraceServiceNetwork:
    def _chain(self, discharge):
        mask = np.ones((1, 4), dtype=bool)
        cell_id = np.array([[1.0, 2.0, 3.0, 4.0]])
        downstream = np.array([[2.0, 3.0, 4.0, np.nan]])
        _, next_flat = build_downstream_index(downstream, cell_id, mask)
        return np.asarray(discharge, dtype=float).reshape(1, 4), next_flat, mask

    def test_the_walk_stops_once_the_share_falls_below_the_threshold(self):
        discharge, next_flat, mask = self._chain([10.0, 20.0, 200.0, 400.0])
        network = trace_service_network(0, 0, discharge, next_flat, mask, min_frac=0.1)
        assert list(network.cols) == [0, 1]

    def test_the_fraction_is_the_discharge_ratio(self):
        discharge, next_flat, mask = self._chain([10.0, 20.0, 200.0, 400.0])
        network = trace_service_network(0, 0, discharge, next_flat, mask, min_frac=0.1)
        assert network.fractions == pytest.approx([1.0, 0.5])

    def test_a_losing_reach_cannot_weight_a_cell_above_one(self):
        discharge, next_flat, mask = self._chain([10.0, 5.0, 200.0, 400.0])
        network = trace_service_network(0, 0, discharge, next_flat, mask, min_frac=0.1)
        assert network.fractions.max() <= 1.0

    def test_cells_outside_the_mask_are_not_serviced(self):
        discharge, next_flat, mask = self._chain([10.0, 20.0, 30.0, 400.0])
        mask[0, 1] = False
        network = trace_service_network(0, 0, discharge, next_flat, mask, min_frac=0.1)
        assert list(network.cols) == [0, 2]

    def test_a_cyclic_flow_direction_terminates(self):
        mask = np.ones((1, 2), dtype=bool)
        cell_id = np.array([[1.0, 2.0]])
        downstream = np.array([[2.0, 1.0]])
        _, next_flat = build_downstream_index(downstream, cell_id, mask)
        discharge = np.array([[10.0, 10.0]])
        network = trace_service_network(0, 0, discharge, next_flat, mask, min_frac=0.1)
        assert len(network) == 2

    def test_max_service_bounds_the_walk(self):
        discharge, next_flat, mask = self._chain([10.0, 10.0, 10.0, 10.0])
        network = trace_service_network(0, 0, discharge, next_flat, mask, max_service=2)
        assert len(network) == 2

    def test_a_dam_without_discharge_still_services_its_own_cell(self):
        discharge, next_flat, mask = self._chain([np.nan, 20.0, 30.0, 40.0])
        network = trace_service_network(0, 0, discharge, next_flat, mask)
        assert len(network) == 1
        assert network.cols[0] == 0


class TestMeanDischarge:
    def test_a_large_fill_value_is_treated_as_missing(self):
        values = np.array([[1.0, 9.96921e36]])
        assert np.isnan(mean_discharge(values, 9.96921e36)[0, 1])

    def test_a_nan_fill_value_does_not_blank_the_field(self):
        values = np.array([[1.0, 2.0]])
        assert np.isfinite(mean_discharge(values, float("nan"))).all()

    def test_a_time_axis_is_averaged_away(self):
        values = np.arange(8, dtype=float).reshape(2, 2, 2)
        assert mean_discharge(values).shape == (2, 2)


class TestSnapToGrid:
    def test_coordinates_land_on_the_nearest_centre(self):
        lat = np.array([-0.5, 0.5])
        lon = np.array([9.5, 10.5])
        rows, cols = snap_to_grid(np.array([0.4]), np.array([10.4]), lat, lon)
        assert (rows[0], cols[0]) == (1, 1)


class TestDamParameterWriter:
    def _write(self, path, network_columns=(0, 1)):
        lat = np.array([0.0, 1.0])
        lon = np.array([0.0, 1.0, 2.0])
        id_map = np.array([[1, 2, 3], [4, 5, 6]], dtype=np.int32)
        network = trace_service_network(
            0, 0,
            np.array([[10.0, 20.0, 1000.0], [1.0, 1.0, 1.0]]),
            build_downstream_index(
                np.array([[2.0, 3.0, np.nan], [np.nan, np.nan, np.nan]]),
                id_map.astype(float),
                np.ones((2, 3), dtype=bool),
            )[1],
            np.ones((2, 3), dtype=bool),
            min_frac=0.1,
        )
        with DamParameterWriter(path, lat, lon, id_map, 1) as writer:
            writer.write_dam(0, dam_id=1, dam_type=1, year=1970, capacity=500.0,
                             inflow_fraction=1.0, network=network)
        return network

    def test_the_service_slice_stores_the_dam_id_not_the_cell_id(self, tmp_path):
        path = tmp_path / "dams.nc"
        self._write(path)
        with Dataset(str(path)) as nc:
            nc["service"].set_auto_mask(False)
            service = np.asarray(nc["service"][0, :, :])
        assert set(service[service > 0].tolist()) == {1}

    def test_nservice_matches_the_marked_cells(self, tmp_path):
        path = tmp_path / "dams.nc"
        network = self._write(path)
        with Dataset(str(path)) as nc:
            nc["service"].set_auto_mask(False)
            service = np.asarray(nc["service"][0, :, :])
            assert int(nc["Nservice"][0]) == len(network) == int((service > 0).sum())

    def test_the_three_dimensional_order_matches_the_plugin(self, tmp_path):
        path = tmp_path / "dams.nc"
        self._write(path)
        with Dataset(str(path)) as nc:
            assert nc["service"].dimensions == ("dam_class", "lat", "lon")
            assert nc["service_fraction"].dimensions == ("dam_class", "lat", "lon")

    def test_untouched_cells_read_back_as_fill(self, tmp_path):
        path = tmp_path / "dams.nc"
        self._write(path)
        with Dataset(str(path)) as nc:
            nc["service"].set_auto_mask(False)
            assert np.asarray(nc["service"][0, 1, 2]) == -1
