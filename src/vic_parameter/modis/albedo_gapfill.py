"""Scientific helpers for VIC-14 albedo gap filling."""

from __future__ import annotations

import numpy as np


def support_weighted_mean(values: np.ndarray, support: np.ndarray) -> tuple[float, float]:
    """Return a support-weighted mean and summed direct support."""
    values = np.asarray(values, dtype="float64")
    support = np.asarray(support, dtype="float64")
    valid = np.isfinite(values) & np.isfinite(support) & (support > 0)
    if not valid.any():
        return np.nan, 0.0
    total = float(support[valid].sum())
    return float(np.sum(values[valid] * support[valid]) / total), total


def latitude_band_indices(lat: np.ndarray, width: float = 5.0) -> np.ndarray:
    """Assign signed-latitude bands anchored at -90 degrees."""
    lat = np.asarray(lat, dtype="float64")
    if width <= 0 or not np.isfinite(width):
        raise ValueError("latitude-band width must be positive and finite")
    return np.floor((lat + 90.0) / width).astype("i2")


def choose_dynamic_provenance(
    active: np.ndarray,
    strict: np.ndarray,
    usable: np.ndarray,
    static_source: np.ndarray,
) -> np.ndarray:
    """Assign exclusive dynamic provenance codes for one month/class.

    Codes: 0 inactive, 1 strict, 2 usable increment, 3 same-cell climatology,
    4 neighbour climatology, 5 latitude-band statistic, 6 global statistic.
    """
    if not (active.shape == strict.shape == usable.shape == static_source.shape):
        raise ValueError("all provenance inputs must have the same shape")
    result = np.zeros(active.shape, dtype="u1")
    strict_valid = active & np.isfinite(strict)
    usable_valid = active & ~strict_valid & np.isfinite(usable)
    result[strict_valid] = 1
    result[usable_valid] = 2
    fallback = active & (result == 0)
    for source, code in ((1, 3), (2, 4), (3, 5), (4, 6)):
        result[fallback & (static_source == source)] = code
    return result
