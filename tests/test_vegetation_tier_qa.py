import numpy as np

from vic_parameter.vegetation_tier_qa import linear_summary, tier_overlap, weighted_mean


def test_weighted_mean_masks_zero_support():
    result = weighted_mean(np.array([2.0, 0.0]), np.array([2.0, 0.0]))
    np.testing.assert_allclose(result[0], 1.0)
    assert np.isnan(result[1])


def test_linear_summary():
    result = linear_summary(np.arange(2003, 2006), np.array([1.0, 2.0, 3.0]))
    assert result["n"] == 3
    np.testing.assert_allclose(result["trend_per_year"], 1.0)
    np.testing.assert_allclose(result["cv"], 0.5)


def test_tier_overlap():
    result = tier_overlap([1, np.nan, 3, 7], [2, 4, np.nan, 7])
    assert result["usable_added"] == 1
    assert result["strict_only"] == 1
    assert result["overlap"] == 2
    np.testing.assert_allclose(result["overlap_mean_absolute_difference"], 0.5)
