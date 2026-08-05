import numpy as np
import pytest

from vic_parameter.soil.cosby import continuous_cosby_1984, remap_depth_intervals


def test_continuous_cosby_returns_ordered_water_contents():
    result = continuous_cosby_1984(40.0, 40.0, 20.0)
    assert result["Ksat"] > 0
    assert result["porosity"] > result["theta_fc"] > result["theta_wp"] > 0
    assert result["expt"] > 3
    assert result["quartz"] == pytest.approx(0.4)


def test_continuous_cosby_rejects_texture_nonclosure():
    with pytest.raises(ValueError, match="close"):
        continuous_cosby_1984(40.0, 40.0, 10.0)


def test_depth_remap_uses_overlap_thickness():
    source_bounds = np.array([0.0, 0.05, 0.15, 0.30, 0.60, 1.0, 2.0])
    target_bounds = np.array([0.0, 0.30, 1.0, 2.0])
    values = np.array([1.0, 2.0, 3.0, 4.0, 5.0, 6.0])
    actual = remap_depth_intervals(values, source_bounds, target_bounds)
    expected_top = (1 * 0.05 + 2 * 0.10 + 3 * 0.15) / 0.30
    expected_middle = (4 * 0.30 + 5 * 0.40) / 0.70
    np.testing.assert_allclose(actual, [expected_top, expected_middle, 6.0])


def test_depth_remap_renormalizes_around_missing_source_layer():
    actual = remap_depth_intervals(
        np.array([2.0, np.nan]),
        np.array([0.0, 0.5, 1.0]),
        np.array([0.0, 1.0]),
    )
    np.testing.assert_allclose(actual, [2.0])
