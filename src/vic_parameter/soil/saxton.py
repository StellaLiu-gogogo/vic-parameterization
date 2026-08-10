"""Saxton residual-water calculation used by the archived VIC soil workflow."""

from __future__ import annotations

import numpy as np


def saxton_residual_moisture(
    sand_percent: np.ndarray,
    clay_percent: np.ndarray,
) -> np.ndarray:
    """Return volumetric residual moisture using the archived Dropper formula.

    The formula evaluates the Saxton retention curve at 1,000,000 kPa. Sand and
    clay are mass percentages. The 1 percent floor reproduces the archived R
    implementation and avoids singular behavior at zero texture fraction.
    """
    sand, clay = np.broadcast_arrays(
        np.asarray(sand_percent, dtype=np.float64),
        np.asarray(clay_percent, dtype=np.float64),
    )
    valid = np.isfinite(sand) & np.isfinite(clay)
    bounded_sand = np.maximum(sand, 1.0)
    bounded_clay = np.maximum(clay, 1.0)
    a = np.exp(
        -4.396
        - 0.0715 * bounded_clay
        - 4.880e-4 * bounded_sand**2
        - 4.285e-5 * bounded_sand**2 * bounded_clay
    ) * 100.0
    b = (
        -3.140
        - 0.00222 * bounded_clay**2
        - 3.484e-5 * bounded_sand**2 * bounded_clay
    )
    residual = np.power(1_000_000.0 / a, 1.0 / b)
    return np.where(valid, residual, np.nan)
