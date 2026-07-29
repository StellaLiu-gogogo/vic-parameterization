import numpy as np
import pytest

from vic_parameter.terrain import (
    aggregate_aligned_mean,
    latitude_cell_weights,
    snow_band_weighted_mean,
)


def test_aligned_mean_ignores_missing_and_reports_support():
    values = np.array([[1.0, 3.0], [5.0, np.nan]])
    mean, support = aggregate_aligned_mean(values, 2, 2)
    assert mean[0, 0] == pytest.approx(3.0)
    assert support[0, 0] == pytest.approx(0.75)


def test_area_weights_change_latitudinal_mean():
    values = np.array([[10.0], [0.0]])
    weights = np.array([1.0, 3.0])
    mean, support = aggregate_aligned_mean(
        values, 2, 1, row_weights=weights
    )
    assert mean[0, 0] == pytest.approx(2.5)
    assert support[0, 0] == pytest.approx(1.0)


def test_latitude_weights_are_positive_north_to_south():
    weights = latitude_cell_weights(84.0, 1 / 120, 10)
    assert weights.shape == (10,)
    assert np.all(weights > 0)


def test_shape_and_mask_validation():
    with pytest.raises(ValueError):
        aggregate_aligned_mean(np.ones((3, 2)), 2, 2)
    with pytest.raises(ValueError):
        aggregate_aligned_mean(
            np.ones((2, 2)), 2, 2, valid=np.ones((2, 1), dtype=bool)
        )


def test_snow_band_interface_mean():
    bands = np.array([[[100.0]], [[300.0]]])
    fractions = np.array([[[0.25]], [[0.75]]])
    assert snow_band_weighted_mean(bands, fractions)[0, 0] == pytest.approx(250)
