"""Explicit barren fallback for canonical-domain cells without terrestrial Cv."""

from __future__ import annotations

import numpy as np


def apply_barren_fallback(
    cv: np.ndarray, active: np.ndarray, *, bare_index: int = -1
) -> tuple[np.ndarray, np.ndarray]:
    """Return closed Cv and a mask identifying newly assigned bare cells.

    ``cv`` has shape ``(class, lat, lon)``. Only active cells whose class sum
    is non-finite or non-positive are changed. Existing valid compositions are
    preserved bit-for-bit.
    """
    values = np.asarray(cv, dtype=np.float32).copy()
    active = np.asarray(active, dtype=bool)
    if values.ndim != 3 or values.shape[1:] != active.shape:
        raise ValueError("cv must be (class,lat,lon) on the active-mask grid")
    if not -values.shape[0] <= bare_index < values.shape[0]:
        raise ValueError("bare_index is outside the class axis")
    finite_nonnegative = np.all(np.isfinite(values) & (values >= 0), axis=0)
    closure = np.sum(np.where(np.isfinite(values), values, 0.0), axis=0)
    fallback = active & (~finite_nonnegative | (closure <= 0))
    values[:, ~active] = np.nan
    values[:, fallback] = 0.0
    values[bare_index, fallback] = 1.0
    return values, fallback


def assert_active_closure(cv: np.ndarray, active: np.ndarray, tolerance: float = 1e-6) -> float:
    """Require every active cell to have finite, nonnegative Cv summing to one."""
    values = np.asarray(cv)
    active = np.asarray(active, dtype=bool)
    selected = values[:, active]
    if not np.all(np.isfinite(selected)):
        raise ValueError("active Cv contains non-finite values")
    if np.any(selected < 0):
        raise ValueError("active Cv contains negative values")
    error = float(np.max(np.abs(np.sum(selected, axis=0) - 1.0)))
    if error > tolerance:
        raise ValueError(f"active Cv closure error {error} exceeds {tolerance}")
    return error
