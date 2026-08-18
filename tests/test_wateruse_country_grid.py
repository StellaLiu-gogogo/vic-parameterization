"""Unit tests for fractional country coverage and national downscaling."""

from __future__ import annotations

import numpy as np
import pytest

from vic_parameter.wateruse_country_grid import (
    CountryFractions,
    conservation_report,
    distribute_national_totals,
    fractions_from_subgrid,
)


class TestFractionsFromSubgrid:
    def test_uniform_cell_gives_full_fraction(self):
        sub = np.full((2, 2), 7, dtype=np.int32)
        cf = fractions_from_subgrid(sub, subsample=2)
        assert cf.country.tolist() == [7]
        assert cf.fraction.tolist() == [1.0]

    def test_split_cell_gives_partial_fractions(self):
        """A border cell must be shared, not assigned to one country."""
        sub = np.array([[1, 1], [2, 2]], dtype=np.int32)
        cf = fractions_from_subgrid(sub, subsample=2)
        shares = dict(zip(cf.country.tolist(), cf.fraction.tolist()))
        assert shares == {1: 0.5, 2: 0.5}

    def test_ocean_reduces_the_fraction_sum_below_one(self):
        sub = np.array([[1, 0], [0, 0]], dtype=np.int32)
        cf = fractions_from_subgrid(sub, subsample=2)
        assert cf.fraction.sum() == pytest.approx(0.25)
        assert cf.total_fraction_per_cell()[0, 0] == pytest.approx(0.25)

    def test_multiple_cells_keep_separate_indices(self):
        sub = np.array([[1, 1, 2, 2], [1, 1, 2, 2]], dtype=np.int32)
        cf = fractions_from_subgrid(sub, subsample=2)
        assert cf.shape == (1, 2)
        assert sorted(zip(cf.cell.tolist(), cf.country.tolist())) == [(0, 1), (1, 2)]

    def test_indivisible_subgrid_is_rejected(self):
        with pytest.raises(ValueError, match="not divisible"):
            fractions_from_subgrid(np.zeros((3, 3), dtype=np.int32), subsample=2)


def two_country_grid():
    """1x4 grid: country 1 owns cells 0-1, country 2 owns cells 2-3."""
    return CountryFractions(
        country=np.array([1, 1, 2, 2]),
        cell=np.array([0, 1, 2, 3]),
        fraction=np.array([1.0, 1.0, 1.0, 1.0]),
        shape=(1, 4),
    )


class TestDistribution:
    def test_national_total_is_conserved(self):
        cf = two_country_grid()
        proxy = np.array([[3.0, 1.0, 1.0, 1.0]])
        out = distribute_national_totals({1: 100.0, 2: 50.0}, cf, proxy)
        assert out[0, :2].sum() == pytest.approx(100.0)
        assert out[0, 2:].sum() == pytest.approx(50.0)

    def test_proxy_sets_the_within_country_split(self):
        cf = two_country_grid()
        proxy = np.array([[3.0, 1.0, 1.0, 1.0]])
        out = distribute_national_totals({1: 100.0}, cf, proxy)
        assert out[0, 0] == pytest.approx(75.0)
        assert out[0, 1] == pytest.approx(25.0)

    def test_zero_proxy_falls_back_to_area_shares(self):
        """A country with no proxy signal must keep its total, not lose it."""
        cf = two_country_grid()
        proxy = np.zeros((1, 4))
        out = distribute_national_totals({1: 100.0}, cf, proxy)
        assert out[0, :2].sum() == pytest.approx(100.0)
        assert out[0, 0] == pytest.approx(50.0)

    def test_inactive_cells_receive_nothing_but_total_is_kept(self):
        cf = two_country_grid()
        proxy = np.array([[3.0, 1.0, 1.0, 1.0]])
        active = np.array([[False, True, True, True]])
        out = distribute_national_totals({1: 100.0}, cf, proxy, active=active)
        assert out[0, 0] == pytest.approx(0.0)
        assert out[0, 1] == pytest.approx(100.0)

    def test_border_cell_is_shared_between_countries(self):
        cf = CountryFractions(
            country=np.array([1, 2]), cell=np.array([0, 0]),
            fraction=np.array([0.5, 0.5]), shape=(1, 1),
        )
        out = distribute_national_totals({1: 10.0, 2: 20.0}, cf, np.ones((1, 1)))
        assert out[0, 0] == pytest.approx(30.0)

    def test_country_absent_from_the_grid_is_reported_not_silently_dropped(self):
        cf = two_country_grid()
        national = {1: 100.0, 2: 50.0, 999: 7.0}
        out = distribute_national_totals(national, cf, np.ones((1, 4)))
        rep = conservation_report(out, national, cf)
        assert rep["countries_without_grid_cells"] == 1
        assert rep["total_dropped_for_missing_countries"] == pytest.approx(7.0)
        assert rep["relative_error"] == pytest.approx(0.0, abs=1e-12)


class TestDissolvedStates:
    def test_alias_covers_the_union_of_successors(self):
        from vic_parameter.wateruse_country_grid import expand_alias_groups

        cf = CountryFractions(
            country=np.array([203, 703]), cell=np.array([0, 1]),
            fraction=np.array([1.0, 1.0]), shape=(1, 2),
        )
        out = expand_alias_groups(cf, {200: [203, 703]})
        assert sorted(out.cell[out.country == 200].tolist()) == [0, 1]
        assert 203 in out.country and 703 in out.country  # originals kept

    def test_dissolved_state_total_is_conserved_over_successors(self):
        from vic_parameter.wateruse_country_grid import expand_alias_groups

        cf = CountryFractions(
            country=np.array([203, 703]), cell=np.array([0, 1]),
            fraction=np.array([1.0, 1.0]), shape=(1, 2),
        )
        out = expand_alias_groups(cf, {200: [203, 703]})
        field = distribute_national_totals({200: 90.0}, out, np.array([[2.0, 1.0]]))
        assert field.sum() == pytest.approx(90.0)
        assert field[0, 0] == pytest.approx(60.0)

    def test_absent_successors_are_skipped(self):
        from vic_parameter.wateruse_country_grid import expand_alias_groups

        cf = CountryFractions(
            country=np.array([1]), cell=np.array([0]),
            fraction=np.array([1.0]), shape=(1, 1),
        )
        out = expand_alias_groups(cf, {999: [42]})
        assert out.country.tolist() == [1]
