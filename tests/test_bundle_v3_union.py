"""Unit tests for the NAT-S v3 union-tile Cv/Nveg logic."""

import numpy as np

from tools.build_natural_static_bundle_v3_union import renormalized_cv


def _cv(planes):
    return np.asarray(planes, dtype="f8")


class TestRenormalizedCv:
    def test_cell_without_new_tiles_is_bit_identical(self):
        # closure deliberately off by 5e-7: renormalizing would change values
        cv = _cv([[[0.6]], [[0.4 - 5e-7]]])
        new = np.zeros_like(cv, dtype=bool)
        out = renormalized_cv(cv, new, 1e-6)
        assert np.array_equal(out, cv)

    def test_new_tile_gets_positive_epsilon_and_cell_sums_to_one(self):
        cv = _cv([[[1.0]], [[0.0]]])
        new = np.array([[[False]], [[True]]])
        out = renormalized_cv(cv, new, 1e-6)
        assert out[1, 0, 0] > 0.0
        np.testing.assert_allclose(out[1, 0, 0], 1e-6 / (1.0 + 1e-6), rtol=1e-12)
        np.testing.assert_allclose(out.sum(axis=0)[0, 0], 1.0, rtol=0, atol=1e-15)

    def test_existing_tiles_shrink_by_at_most_n_epsilon(self):
        cv = _cv([[[0.7]], [[0.3]], [[0.0]], [[0.0]]])
        new = np.array([[[False]], [[False]], [[True]], [[True]]])
        out = renormalized_cv(cv, new, 1e-6)
        delta = np.abs(out[:2, 0, 0] - cv[:2, 0, 0])
        assert delta.max() <= 2 * 1e-6
        np.testing.assert_allclose(out.sum(axis=0)[0, 0], 1.0, rtol=0, atol=1e-15)

    def test_inactive_nan_cells_are_preserved(self):
        cv = np.full((2, 1, 1), np.nan)
        new = np.zeros_like(cv, dtype=bool)
        out = renormalized_cv(cv, new, 1e-6)
        assert np.isnan(out).all()

    def test_all_new_tiles_still_normalize(self):
        # barren-fallback cell gaining one tile keeps barren dominant
        cv = _cv([[[1.0]], [[0.0]]])
        new = np.array([[[False]], [[True]]])
        out = renormalized_cv(cv, new, 1e-6)
        assert out[0, 0, 0] < 1.0
        assert out[0, 0, 0] > 0.999
