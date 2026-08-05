import numpy as np
import pytest

from vic_parameter.soil.legacy_texture import (
    aggregate_historical_surface,
    average_texture_classes,
    lookup_texture_class,
    lookup_texture_membership,
)


def test_loamy_sand_matches_archived_cosby_table():
    result = lookup_texture_class(np.array([2]))
    assert result["Ksat"][0] == pytest.approx(1216.31)
    assert result["porosity"][0] == pytest.approx(0.421)
    assert result["theta_fc"][0] == pytest.approx(0.146062)
    assert result["theta_wp"][0] == pytest.approx(0.0596258)
    assert result["expt"][0] == pytest.approx(11.52)
    assert result["Wcr_FRACT"][0] == pytest.approx(0.8 * 0.146062 / 0.421)
    assert result["Wpwp_FRACT"][0] == pytest.approx(0.0596258 / 0.421)


def test_unknown_texture_is_missing():
    result = lookup_texture_class(np.array([-2, -1, 12]))
    assert np.isnan(result["Ksat"]).all()


def test_border_class_uses_texture2prop_arithmetic_mean():
    result = average_texture_classes((3, 6))
    assert result["Ksat"] == pytest.approx((451.903 + 384.632) / 2)
    assert result["cosby_b"] == pytest.approx((4.74 + 6.77) / 2)
    expected_wcr = 0.8 * ((0.223241 + 0.251932) / 2) / ((0.434 + 0.404) / 2)
    assert result["Wcr_FRACT"] == pytest.approx(expected_wcr)


def test_pure_silt_membership_is_explicit_missing():
    membership = np.zeros((1, 12), dtype=bool)
    membership[0, 11] = True
    result = lookup_texture_membership(membership)
    assert np.isnan(result["Ksat"][0])
    assert result["silt_membership"][0]


def test_historical_aggregation_ignores_ocean_and_void():
    source = np.array([[2.0, -1.0], [-2.0, 4.0]])
    actual = aggregate_historical_surface(source, 2)
    np.testing.assert_allclose(actual, [[3.0]])


def test_historical_aggregation_preserves_all_ocean_and_all_void():
    ocean = aggregate_historical_surface(np.full((2, 2), -2.0), 2)
    void = aggregate_historical_surface(np.full((2, 2), -1.0), 2)
    np.testing.assert_allclose(ocean, [[-2.0]])
    np.testing.assert_allclose(void, [[-1.0]])
