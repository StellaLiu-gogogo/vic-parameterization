"""Core operations for VIC grid-cell terrain parameters.

Snow-band construction deliberately lives outside this module.  This module
only produces and validates the grid-cell mean elevation (``elev``) that VIC's
image driver always reads.
"""

from __future__ import annotations

import numpy as np


def latitude_cell_weights(
    north: float, resolution: float, nrows: int
) -> np.ndarray:
    """Return exact spherical area weights for north-to-south raster rows.

    Longitude width is constant and therefore cancels in a weighted mean.
    """
    edges = north - np.arange(nrows + 1, dtype=np.float64) * resolution
    weights = np.sin(np.deg2rad(edges[:-1])) - np.sin(np.deg2rad(edges[1:]))
    if np.any(weights <= 0):
        raise ValueError("latitude rows must run north-to-south")
    return weights


def aggregate_aligned_mean(
    values: np.ndarray,
    factor_y: int,
    factor_x: int,
    *,
    row_weights: np.ndarray | None = None,
    valid: np.ndarray | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Aggregate an exactly aligned raster and return mean and valid fraction.

    Missing source pixels do not contribute to either numerator or
    denominator. ``valid_fraction`` is area-weighted when ``row_weights`` is
    supplied.  No decision about coastal filling or negative elevations is
    made here.
    """
    values = np.asarray(values, dtype=np.float64)
    if values.ndim != 2:
        raise ValueError("values must be two-dimensional")
    ny, nx = values.shape
    if factor_y <= 0 or factor_x <= 0:
        raise ValueError("aggregation factors must be positive")
    if ny % factor_y or nx % factor_x:
        raise ValueError("source shape must be divisible by aggregation factors")

    if valid is None:
        valid = np.isfinite(values)
    else:
        valid = np.asarray(valid, dtype=bool)
        if valid.shape != values.shape:
            raise ValueError("valid mask must match values")
        valid = valid & np.isfinite(values)

    if row_weights is None:
        row_weights = np.ones(ny, dtype=np.float64)
    else:
        row_weights = np.asarray(row_weights, dtype=np.float64)
        if row_weights.shape != (ny,) or np.any(row_weights <= 0):
            raise ValueError("row_weights must be positive with length nrows")

    out_y, out_x = ny // factor_y, nx // factor_x
    blocks = values.reshape(out_y, factor_y, out_x, factor_x)
    good = valid.reshape(out_y, factor_y, out_x, factor_x)
    weights = np.broadcast_to(
        row_weights[:, None], values.shape
    ).reshape(out_y, factor_y, out_x, factor_x)
    valid_weights = weights * good

    denominator = valid_weights.sum(axis=(1, 3))
    numerator = np.where(good, blocks, 0.0)
    numerator = (numerator * weights).sum(axis=(1, 3))
    total_weights = weights.sum(axis=(1, 3))

    mean = np.full((out_y, out_x), np.nan, dtype=np.float64)
    np.divide(numerator, denominator, out=mean, where=denominator > 0)
    return mean, denominator / total_weights


def snow_band_weighted_mean(
    band_elevation: np.ndarray, area_fraction: np.ndarray
) -> np.ndarray:
    """Calculate the mean elevation that VIC derives from snow bands."""
    band_elevation = np.asarray(band_elevation, dtype=np.float64)
    area_fraction = np.asarray(area_fraction, dtype=np.float64)
    if band_elevation.shape != area_fraction.shape or band_elevation.ndim < 1:
        raise ValueError("band elevation and area fraction shapes must match")
    if np.any(area_fraction < 0):
        raise ValueError("area fractions cannot be negative")
    return np.sum(band_elevation * area_fraction, axis=0)
