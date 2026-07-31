"""Numerical kernels for support-weighted albedo physical QA."""

from __future__ import annotations

import numpy as np


def support_weighted_composite(
    values: np.ndarray, support: np.ndarray, *, axis: int | tuple[int, ...] = 0
) -> np.ndarray:
    """Combine values using positive finite support, ignoring invalid pairs."""
    values = np.asarray(values, dtype="float64")
    support = np.asarray(support, dtype="float64")
    if values.shape != support.shape:
        raise ValueError("values and support must have identical shapes")
    valid = np.isfinite(values) & np.isfinite(support) & (support > 0)
    weights = np.where(valid, support, 0.0)
    numerator = np.sum(np.where(valid, values * support, 0.0), axis=axis)
    denominator = np.sum(weights, axis=axis)
    result = np.full(np.shape(numerator), np.nan, dtype="float64")
    np.divide(numerator, denominator, out=result, where=denominator > 0)
    return result


def seasonal_amplitude(monthly: np.ndarray, *, axis: int = 0) -> np.ndarray:
    """Return max-minus-min where at least two monthly values are finite."""
    monthly = np.asarray(monthly, dtype="float64")
    finite = np.isfinite(monthly)
    count = np.sum(finite, axis=axis)
    maximum = np.max(np.where(finite, monthly, -np.inf), axis=axis)
    minimum = np.min(np.where(finite, monthly, np.inf), axis=axis)
    return np.where(count >= 2, maximum - minimum, np.nan)


def summarize_values(values: np.ndarray, support: np.ndarray) -> dict[str, float | int | None]:
    """Summarize supported physical values for a streaming-friendly report."""
    values = np.asarray(values)
    support = np.asarray(support)
    supported = np.isfinite(support) & (support > 0)
    valid = supported & np.isfinite(values)
    selected = values[valid]
    return {
        "supported_count": int(supported.sum()),
        "valid_count": int(valid.sum()),
        "missing_value_with_support_count": int((supported & ~np.isfinite(values)).sum()),
        "below_zero_count": int((valid & (values < 0)).sum()),
        "above_one_count": int((valid & (values > 1)).sum()),
        "minimum": float(selected.min()) if selected.size else None,
        "maximum": float(selected.max()) if selected.size else None,
        "sum": float(selected.sum(dtype="float64")) if selected.size else 0.0,
    }
