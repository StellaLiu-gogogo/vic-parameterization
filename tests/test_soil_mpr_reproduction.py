import numpy as np

from vic_parameter.soil.mpr_reproduction import (
    coordinate_bounds,
    mpr_mean,
    nauta_native_transfer,
    overlap_matrix,
    regular_target_grid,
    snap_roundoff_below_lower_bound,
)


def test_coordinate_overlap_preserves_shifted_edge_weights():
    source = coordinate_bounds(np.array([0.04, 0.14, 0.24]))
    target = np.array([[0.0, 0.2]])
    np.testing.assert_allclose(overlap_matrix(target, source), [[0.09, 0.1, 0.01]])


def test_mpr_arithmetic_and_harmonic_means_are_missing_aware():
    values = np.array([[1.0, 2.0], [4.0, np.nan]])
    weights = np.array([[0.5, 0.5]])
    arithmetic = mpr_mean(values, weights, weights)
    harmonic = mpr_mean(values, weights, weights, power=-1.0)
    np.testing.assert_allclose(arithmetic, [[7.0 / 3.0]])
    np.testing.assert_allclose(harmonic, [[12.0 / 7.0]])


def test_historical_phi_conversion_and_critical_curve_are_preserved():
    result = nauta_native_transfer(40.0, 40.0, 20.0, 1400.0)
    expected_phi = (0.0980665 / 100.0) * 10.0 ** (1.54 - 0.0095 * 40 + 0.0063 * 40)
    np.testing.assert_allclose(result["phi_s_native"], expected_phi)
    assert result["theta_cr_native"] / result["porosity_native"] > (
        0.7 * result["theta_fc_native"] / result["porosity_native"]
    )


def test_regular_target_grid_is_five_arc_minutes():
    lat, lon, lat_bounds, lon_bounds = regular_target_grid(-68, -67, -4, -3)
    assert lat.shape == lon.shape == (12,)
    np.testing.assert_allclose(lat_bounds[[0, -1]], [[-4, -47 / 12], [-37 / 12, -3]])
    np.testing.assert_allclose(lon_bounds[[0, -1]], [[-68, -815 / 12], [-805 / 12, -67]])


def test_roundoff_snap_is_bounded_and_fail_closed():
    values, count = snap_roundoff_below_lower_bound(
        np.array([0.3, 0.3 - 1e-16, 0.4, np.nan]), 0.3
    )
    assert count == 1
    np.testing.assert_equal(values[:3], [0.3, 0.3, 0.4])
    with np.testing.assert_raises(ValueError):
        snap_roundoff_below_lower_bound(np.array([0.3 - 1e-6]), 0.3)
