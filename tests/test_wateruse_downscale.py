"""Unit tests for the 0.5-degree to 5-arcmin conservative downscaling."""

from __future__ import annotations

import numpy as np
import pytest

from vic_parameter.wateruse_downscale import (
    aggregate_children_to_parent,
    distribute_parent_to_children,
)


class TestConservation:
    def test_proxy_split_conserves_the_parent_total(self):
        parent = np.array([[100.0]])
        proxy = np.zeros((6, 6)); proxy[0, 0] = 3.0; proxy[0, 1] = 1.0
        child, rep = distribute_parent_to_children(parent, proxy)
        assert child.sum() == pytest.approx(100.0)
        assert child[0, 0] == pytest.approx(75.0)
        assert child[0, 1] == pytest.approx(25.0)
        assert rep["parents_using_proxy"] == 1

    def test_empty_proxy_falls_back_to_an_even_split(self):
        """This is the legacy failure mode: the whole parent used to be zeroed."""
        parent = np.array([[36.0]])
        child, rep = distribute_parent_to_children(parent, np.zeros((6, 6)))
        assert child.sum() == pytest.approx(36.0)
        assert np.allclose(child, 1.0)
        assert rep["parents_using_even_fallback"] == 1
        assert rep["total_lost"] == pytest.approx(0.0)

    def test_inactive_children_get_nothing_but_total_is_kept(self):
        parent = np.array([[36.0]])
        active = np.zeros((6, 6), dtype=bool); active[0, :] = True
        child, _ = distribute_parent_to_children(parent, np.zeros((6, 6)), active=active)
        assert child.sum() == pytest.approx(36.0)
        assert np.allclose(child[0, :], 6.0)
        assert child[1:, :].sum() == pytest.approx(0.0)

    def test_proxy_outside_the_active_mask_is_ignored(self):
        parent = np.array([[10.0]])
        proxy = np.zeros((6, 6)); proxy[5, 5] = 99.0; proxy[0, 0] = 1.0
        active = np.ones((6, 6), dtype=bool); active[5, 5] = False
        child, _ = distribute_parent_to_children(parent, proxy, active=active)
        assert child[0, 0] == pytest.approx(10.0)
        assert child[5, 5] == pytest.approx(0.0)

    def test_parent_without_any_active_child_is_reported_not_hidden(self):
        parent = np.array([[7.0]])
        child, rep = distribute_parent_to_children(
            parent, np.zeros((6, 6)), active=np.zeros((6, 6), dtype=bool)
        )
        assert child.sum() == pytest.approx(0.0)
        assert rep["parents_without_active_child"] == 1
        assert rep["total_lost"] == pytest.approx(7.0)

    def test_multiple_parents_are_independent(self):
        parent = np.array([[10.0, 20.0]])
        proxy = np.zeros((6, 12)); proxy[0, 0] = 1.0; proxy[0, 6] = 1.0
        child, rep = distribute_parent_to_children(parent, proxy)
        assert child[0, 0] == pytest.approx(10.0)
        assert child[0, 6] == pytest.approx(20.0)
        assert rep["relative_error"] == pytest.approx(0.0)

    def test_negative_proxy_is_clamped(self):
        parent = np.array([[10.0]])
        proxy = np.full((6, 6), -1.0); proxy[0, 0] = 2.0
        child, _ = distribute_parent_to_children(parent, proxy)
        assert child[0, 0] == pytest.approx(10.0)

    def test_nan_proxy_is_treated_as_zero(self):
        parent = np.array([[10.0]])
        proxy = np.full((6, 6), np.nan); proxy[0, 0] = 1.0
        child, _ = distribute_parent_to_children(parent, proxy)
        assert child[0, 0] == pytest.approx(10.0)

    def test_grid_mismatch_is_rejected(self):
        with pytest.raises(ValueError, match="does not match"):
            distribute_parent_to_children(np.zeros((2, 2)), np.zeros((6, 6)))


class TestRoundTrip:
    def test_aggregate_recovers_the_parent_field(self):
        rng = np.random.default_rng(0)
        parent = rng.uniform(0, 100, size=(4, 5))
        proxy = rng.uniform(0, 1, size=(24, 30))
        child, _ = distribute_parent_to_children(parent, proxy)
        assert np.allclose(aggregate_children_to_parent(child), parent)
