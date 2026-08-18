import numpy as np

from tools.build_version_a_option2_union_mask import seasonal_fallow_support


def test_seasonal_fallow_support_requires_crop_and_seasonality():
    crop = np.array([[0.4, 0.0, 0.3, 0.2]])
    lower_rf = np.zeros((12, 1, 4))
    lower_ir = np.zeros_like(lower_rf)
    upper_rf = np.zeros_like(lower_rf)
    upper_ir = np.zeros_like(lower_rf)
    lower_rf[:, 0, 0] = [1, 0] * 6
    lower_rf[:, 0, 1] = [1, 0] * 6
    lower_rf[:, 0, 2] = 1
    assert np.array_equal(
        seasonal_fallow_support(crop, lower_rf, lower_ir, upper_rf, upper_ir, 0),
        [[True, False, False, False]],
    )


def test_seasonal_fallow_support_uses_interpolated_months():
    crop = np.array([[0.5]])
    lower_rf = np.ones((12, 1, 1))
    upper_rf = np.ones((12, 1, 1))
    upper_rf[0] = 0
    zeros = np.zeros_like(lower_rf)
    assert seasonal_fallow_support(crop, lower_rf, zeros, upper_rf, zeros, 0.5).item()
