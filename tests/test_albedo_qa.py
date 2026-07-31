import numpy as np

from vic_parameter.albedo_qa import (
    seasonal_amplitude,
    summarize_values,
    support_weighted_composite,
)


def test_support_weighted_composite_ignores_invalid_pairs() -> None:
    values = np.array([[0.2, 0.9], [0.6, np.nan], [0.8, 0.1]])
    support = np.array([[1.0, 0.0], [3.0, 2.0], [np.nan, 2.0]])
    result = support_weighted_composite(values, support, axis=0)
    np.testing.assert_allclose(result, [0.5, 0.1])


def test_seasonal_amplitude_requires_two_months() -> None:
    monthly = np.array([[0.1, np.nan, 0.2], [0.6, 0.4, np.nan]])
    result = seasonal_amplitude(monthly)
    assert np.isclose(result[0], 0.5)
    assert np.isnan(result[1])
    assert np.isnan(result[2])


def test_summarize_values_reports_physical_range() -> None:
    result = summarize_values(
        np.array([-0.1, 0.2, 1.1, np.nan]), np.array([1.0, 1.0, 1.0, 1.0])
    )
    assert result["valid_count"] == 3
    assert result["missing_value_with_support_count"] == 1
    assert result["below_zero_count"] == 1
    assert result["above_one_count"] == 1
