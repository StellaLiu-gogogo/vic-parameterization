"""Unit tests for the sectoral groundwater fraction construction."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from vic_parameter.wateruse_gwfrac import arc_id_to_grid, fill_nearest, replicate_to_children


class TestArcIdJoin:
    def _grids(self):
        return np.array([0.25, -0.25]), np.array([-0.25, 0.25])

    def test_values_land_on_the_matching_cell(self):
        lat, lon = self._grids()
        values = pd.DataFrame({"Arc_ID": [1], "VALUE": [0.7]})
        lookup = pd.DataFrame({"Arc_ID": [1], "lon": [0.25], "lat": [-0.25]})
        grid = arc_id_to_grid(values, lookup, lat, lon)
        assert grid[1, 1] == pytest.approx(0.7)
        assert np.isnan(grid[0, 0])

    def test_arc_ids_absent_from_the_lookup_are_skipped(self):
        lat, lon = self._grids()
        values = pd.DataFrame({"Arc_ID": [1, 99], "VALUE": [0.7, 0.9]})
        lookup = pd.DataFrame({"Arc_ID": [1], "lon": [0.25], "lat": [-0.25]})
        assert np.isfinite(arc_id_to_grid(values, lookup, lat, lon)).sum() == 1

    def test_coordinates_off_the_grid_are_skipped(self):
        lat, lon = self._grids()
        values = pd.DataFrame({"Arc_ID": [1], "VALUE": [0.7]})
        lookup = pd.DataFrame({"Arc_ID": [1], "lon": [77.25], "lat": [-0.25]})
        assert not np.isfinite(arc_id_to_grid(values, lookup, lat, lon)).any()


class TestFillNearest:
    def test_gap_takes_the_neighbour_value(self):
        field = np.array([[0.4, np.nan, 0.6]])
        target = np.ones((1, 3), dtype=bool)
        out, rep = fill_nearest(field, target)
        assert out[0, 1] == pytest.approx(0.5)
        assert rep["filled"] == 1
        assert rep["max_fill_step"] == 1

    def test_longitude_wraps_but_latitude_does_not(self):
        field = np.array([[np.nan, 0.8]])
        out, _ = fill_nearest(field, np.ones((1, 2), dtype=bool))
        assert out[0, 0] == pytest.approx(0.8)

    def test_cells_outside_the_target_are_left_alone(self):
        field = np.array([[0.4, np.nan]])
        target = np.array([[True, False]])
        out, rep = fill_nearest(field, target)
        assert np.isnan(out[0, 1])
        assert rep["filled"] == 0

    def test_unreachable_cells_are_reported_not_invented(self):
        field = np.full((1, 3), np.nan)
        out, rep = fill_nearest(field, np.ones((1, 3), dtype=bool))
        assert rep["still_missing"] == 3
        assert not np.isfinite(out).any()

    def test_multi_step_fill_records_the_reach(self):
        field = np.full((1, 5), np.nan); field[0, 0] = 1.0
        target = np.ones((1, 5), dtype=bool)
        _, rep = fill_nearest(field, target, max_steps=12)
        assert rep["still_missing"] == 0
        assert rep["max_fill_step"] >= 2

    def test_step_budget_is_respected(self):
        field = np.full((1, 9), np.nan); field[0, 0] = 1.0
        _, rep = fill_nearest(field, np.ones((1, 9), dtype=bool), max_steps=1)
        assert rep["still_missing"] > 0


class TestReplication:
    def test_parent_value_is_repeated_over_children(self):
        parent = np.array([[0.3, 0.9]])
        child = replicate_to_children(parent, factor=6)
        assert child.shape == (6, 12)
        assert np.all(child[:, :6] == 0.3)
        assert np.all(child[:, 6:] == 0.9)

    def test_replication_does_not_change_the_value_range(self):
        parent = np.array([[0.0, 1.0]])
        child = replicate_to_children(parent, factor=6)
        assert child.min() == 0.0 and child.max() == 1.0
