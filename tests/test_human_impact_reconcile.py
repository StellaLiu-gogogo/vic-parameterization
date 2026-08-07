import numpy as np

from vic_parameter.human_impact.reconcile import (
    interpolate_snapshots,
    occupancy_targets,
    reconcile_raw_classes,
)


def test_occupancy_candidates_use_lower_midpoint_and_upper():
    result = occupancy_targets(
        np.array([[0.1]], dtype=np.float32),
        np.array([[20.0]], dtype=np.float32),
        np.array([[40.0]], dtype=np.float32),
        np.array([[1_000_000.0]], dtype=np.float64),
    )
    assert result["L"][0, 0] == np.float32(0.4)
    assert result["M"][0, 0] == np.float32(0.5)
    assert result["U"][0, 0] == np.float32(0.6)


def test_reconciliation_conserves_raw_area_and_protects_classes():
    raw = np.zeros((16, 1, 2), dtype=np.float32)
    raw[1] = [0.2, 0.2]  # protected forest
    raw[10] = [0.3, 0.05]  # grass
    raw[9] = [0.1, 0.05]  # savanna
    raw[12] = [0.1, 0.1]  # crop
    raw[15] = [0.3, 0.1]  # barren
    result = reconcile_raw_classes(raw, np.array([[0.6, 0.5]], dtype=np.float32))
    np.testing.assert_allclose(result["raw"].sum(axis=0), raw.sum(axis=0), atol=1e-7)
    np.testing.assert_array_equal(result["raw"][1], raw[1])
    np.testing.assert_allclose(result["from_low_vegetation"], [[0.4, 0.1]])
    np.testing.assert_allclose(result["from_barren"], [[0.1, 0.1]])
    np.testing.assert_allclose(result["unmet_increment"], [[0.0, 0.2]])
    np.testing.assert_allclose(np.nansum(result["Cv"], axis=0), 1.0, atol=1e-7)


def test_snapshot_interpolation_and_post_2015_hold():
    snapshots = {year: np.array([value], dtype=np.float32) for year, value in ((2000, 0), (2005, 5), (2010, 10), (2015, 15))}
    field, rule = interpolate_snapshots(2003, snapshots)
    np.testing.assert_allclose(field, [3])
    assert rule == "linear_2000_2005_weight_0.6"
    field, rule = interpolate_snapshots(2022, snapshots)
    np.testing.assert_array_equal(field, [15])
    assert rule == "hold_2015"


def test_snapshot_interpolation_with_v2_2020_anchor():
    years = (2000, 2005, 2010, 2015, 2020)
    snapshots = {year: np.array([year], dtype=np.float32) for year in years}
    field, rule = interpolate_snapshots(2018, snapshots, years)
    np.testing.assert_allclose(field, [2018])
    assert rule == "linear_2015_2020_weight_0.6"
    field, rule = interpolate_snapshots(2022, snapshots, years)
    np.testing.assert_array_equal(field, [2020])
    assert rule == "hold_2020"
