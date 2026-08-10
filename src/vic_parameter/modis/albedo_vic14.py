"""Support-weighted conversion of LC_Type2 albedo slots to VIC-14."""

from __future__ import annotations

import numpy as np

from vic_parameter.landcover import LCTYPE2_TO_VIC14


def remap_weighted_field(
    field: np.ndarray, support: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """Remap a leading 16-class mean and additive support to VIC-14.

    Raw classes 12 and 14 are combined from their supported numerators, not
    by averaging the two class means. Water (raw class 0) is excluded.
    """
    field = np.asarray(field, dtype="float32")
    support = np.asarray(support, dtype="float32")
    if field.shape != support.shape or field.ndim < 1 or field.shape[0] != 16:
        raise ValueError("field and support must share a leading 16-class axis")

    shape = (14,) + field.shape[1:]
    mapped_field = np.full(shape, np.nan, dtype="float32")
    mapped_support = np.zeros(shape, dtype="float32")
    for target, sources in enumerate(LCTYPE2_TO_VIC14):
        source_field = field[list(sources)]
        source_support = support[list(sources)]
        valid = np.isfinite(source_field) & np.isfinite(source_support) & (source_support > 0)
        weights = np.where(valid, source_support, 0.0)
        numerator = np.sum(np.where(valid, source_field * source_support, 0.0), axis=0)
        denominator = np.sum(weights, axis=0)
        np.divide(
            numerator,
            denominator,
            out=mapped_field[target],
            where=denominator > 0,
        )
        mapped_support[target] = denominator
    return mapped_field, mapped_support


def apply_activity_mask(values: np.ndarray, cv: np.ndarray) -> np.ndarray:
    """Mask class fields where annual thresholded Cv is not active."""
    values = np.asarray(values)
    cv = np.asarray(cv)
    if values.ndim != 4 or values.shape[1:] != cv.shape or cv.shape[0] != 14:
        raise ValueError("expected values(month,class,lat,lon) and Cv(class,lat,lon)")
    return np.where(np.isfinite(cv)[None] & (cv[None] > 0), values, np.nan)
