import numpy as np

from vic_parameter.soil.saxton import saxton_residual_moisture


def test_saxton_residual_matches_archived_formula_evaluation():
    sand = np.array([40.0])
    clay = np.array([20.0])
    a = np.exp(-4.396 - 0.0715 * clay - 4.880e-4 * sand**2 - 4.285e-5 * sand**2 * clay) * 100
    b = -3.140 - 0.00222 * clay**2 - 3.484e-5 * sand**2 * clay
    expected = (1_000_000 / a) ** (1 / b)
    np.testing.assert_allclose(saxton_residual_moisture(sand, clay), expected)


def test_saxton_residual_preserves_missing_and_floors_zero_texture():
    result = saxton_residual_moisture([0.0, np.nan], [0.0, 20.0])
    assert np.isfinite(result[0]) and result[0] > 0
    assert np.isnan(result[1])
