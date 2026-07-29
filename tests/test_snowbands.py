import numpy as np
import pytest

from vic_parameter.snowbands import (
    aggregate_cell,
    required_band_count,
    validate_active_cell,
)


def test_single_flat_band():
    result = aggregate_cell(np.full(100, 123.0), band_width_m=1000, max_bands=5)
    assert result.active_bands == 1
    # Inactive fixed-dimension slots use cell mean elevation, hence Tfactor=0.
    np.testing.assert_allclose(result.elevation, [123, 123, 123, 123, 123])
    np.testing.assert_allclose(result.area_fraction, [1, 0, 0, 0, 0])
    validate_active_cell(result)


def test_historical_minimum_anchored_bands():
    result = aggregate_cell(
        np.array([-100, 0, 899, 900, 901, 1900]),
        band_width_m=1000,
        max_bands=5,
    )
    # R cut uses right-closed intervals: [-100, 900] and (900, 1900].
    assert result.active_bands == 2
    np.testing.assert_allclose(result.area_fraction[:2], [4 / 6, 2 / 6])
    np.testing.assert_allclose(result.elevation[:2], [424.75, 1400.5])
    validate_active_cell(result)


def test_missing_values_are_ignored():
    result = aggregate_cell(
        np.array([0.0, 100.0, np.nan]), band_width_m=1000, max_bands=2
    )
    assert result.mean_elevation == 50
    validate_active_cell(result)


def test_empty_and_excess_bands_fail_explicitly():
    with pytest.raises(ValueError, match="no valid"):
        aggregate_cell(np.array([np.nan]), band_width_m=1000, max_bands=5)
    with pytest.raises(ValueError, match="exceeding"):
        aggregate_cell(np.array([0, 6000]), band_width_m=1000, max_bands=5)


def test_global_dimension_count_respects_right_closed_upper_boundary():
    assert required_band_count(np.array([0, 0]), band_width_m=1000) == 1
    assert required_band_count(np.array([0, 1000]), band_width_m=1000) == 1
    assert required_band_count(np.array([0, 1001]), band_width_m=1000) == 2
