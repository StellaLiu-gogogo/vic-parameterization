import numpy as np
import pytest

from vic_parameter.human_impact.monthly_landuse import crop_to_barren_monthly_cv, snapshot_bracket


def annual_cell() -> np.ndarray:
    cv = np.zeros((16, 1, 1), dtype=np.float32)
    cv[0] = 0.5
    cv[11] = 0.2
    cv[13] = 0.2
    cv[14] = 0.1
    return cv


def test_monthly_crop_area_moves_to_barren_and_returns_at_peak():
    rf = np.zeros((12, 1, 1), dtype=np.float32)
    irrigated = np.zeros_like(rf)
    paddy = np.zeros_like(rf)
    rf[0] = 2
    irrigated[0] = 1
    paddy[0] = 0.25
    rf[1] = 1
    irrigated[1] = 0.5
    paddy[1] = 0.25
    monthly, fallow = crop_to_barren_monthly_cv(annual_cell(), rf, irrigated, paddy)
    assert np.allclose(monthly.sum(axis=1), 1)
    assert np.isclose(monthly[0, 11, 0, 0], 1 / 3)
    assert np.isclose(monthly[0, 13, 0, 0], 0.125)
    assert np.isclose(monthly[0, 14, 0, 0], 1 / 24)
    assert np.isclose(fallow[0, 0, 0], 0)
    assert np.isclose(fallow[1, 0, 0], 0.25)
    assert np.isclose(monthly[2, 15, 0, 0], 0.5)


def test_no_mirca_support_retains_annual_crop_composition():
    zeros = np.zeros((12, 1, 1), dtype=np.float32)
    monthly, fallow = crop_to_barren_monthly_cv(annual_cell(), zeros, zeros, zeros)
    assert np.allclose(monthly, annual_cell()[None, ...])
    assert np.all(fallow == 0)


def test_roundoff_fallow_is_restored_to_crop():
    annual = annual_cell()
    rf = np.full((12, 1, 1), 0.1)
    irrigated = np.full((12, 1, 1), 0.2)
    paddy = np.full((12, 1, 1), 0.05)
    monthly, fallow = crop_to_barren_monthly_cv(annual, rf, irrigated, paddy)
    assert np.all(fallow == 0)
    assert np.allclose(monthly.sum(axis=1), 1)


def test_paddy_cannot_exceed_irrigated_area():
    zeros = np.zeros((12, 1, 1), dtype=np.float32)
    paddy = zeros.copy()
    paddy[0] = 1
    with pytest.raises(ValueError, match="paddy area"):
        crop_to_barren_monthly_cv(annual_cell(), zeros, zeros, paddy)


def test_snapshot_bracket_interpolates_and_holds_2020():
    assert snapshot_bracket(2003) == (2000, 2005, 0.6, "linear_2000_2005_weight_0.60")
    assert snapshot_bracket(2015) == (2010, 2015, 1.0, "linear_2010_2015_weight_1.00")
    assert snapshot_bracket(2022) == (2020, 2020, 0.0, "hold_2020")
