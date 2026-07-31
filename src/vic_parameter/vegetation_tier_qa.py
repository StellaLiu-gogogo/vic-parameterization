"""Small numerical kernels used by global vegetation QA."""

from __future__ import annotations

import numpy as np


def weighted_mean(numerator: np.ndarray, denominator: np.ndarray) -> np.ndarray:
    """Return numerator/denominator and NaN where no positive support exists."""
    numerator = np.asarray(numerator, dtype="float64")
    denominator = np.asarray(denominator, dtype="float64")
    result = np.full(np.broadcast_shapes(numerator.shape, denominator.shape), np.nan)
    np.divide(numerator, denominator, out=result, where=denominator > 0)
    return result


def linear_summary(years: np.ndarray, values: np.ndarray) -> dict[str, float | None]:
    """Summarize interannual variability and an ordinary least-squares trend."""
    years = np.asarray(years, dtype="float64")
    values = np.asarray(values, dtype="float64")
    valid = np.isfinite(years) & np.isfinite(values)
    if not np.any(valid):
        return {"n": 0, "mean": None, "sd": None, "cv": None, "trend_per_year": None}
    x, y = years[valid], values[valid]
    mean = float(y.mean())
    sd = float(y.std(ddof=1)) if y.size > 1 else 0.0
    trend = float(np.polyfit(x, y, 1)[0]) if y.size > 1 else None
    return {
        "n": int(y.size),
        "mean": mean,
        "sd": sd,
        "cv": sd / abs(mean) if mean != 0 else None,
        "trend_per_year": trend,
    }


def tier_overlap(strict: np.ndarray, usable: np.ndarray) -> dict[str, float | int]:
    """Count support relationships and value differences between two tiers."""
    strict = np.asarray(strict, dtype="float64")
    usable = np.asarray(usable, dtype="float64")
    sf, uf = np.isfinite(strict), np.isfinite(usable)
    both = sf & uf
    delta = usable[both] - strict[both]
    return {
        "strict_valid": int(sf.sum()),
        "usable_valid": int(uf.sum()),
        "usable_added": int((~sf & uf).sum()),
        "strict_only": int((sf & ~uf).sum()),
        "overlap": int(both.sum()),
        "overlap_mean_signed_difference": float(delta.mean()) if delta.size else None,
        "overlap_mean_absolute_difference": (
            float(np.abs(delta).mean()) if delta.size else None
        ),
        "overlap_max_absolute_difference": (
            float(np.abs(delta).max()) if delta.size else None
        ),
    }
