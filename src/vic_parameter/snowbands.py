"""Pure numerical helpers for VIC snow-band parameter generation."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class SnowBands:
    """Snow-band statistics for one VIC grid cell."""

    elevation: np.ndarray
    area_fraction: np.ndarray
    precipitation_fraction: np.ndarray
    mean_elevation: float
    active_bands: int


def required_band_count(
    dem_values: np.ndarray, *, band_width_m: float
) -> int:
    """Return the number of minimum-anchored, right-closed elevation bands."""
    if band_width_m <= 0:
        raise ValueError("band_width_m must be positive")
    values = np.asarray(dem_values, dtype=np.float64).ravel()
    values = values[np.isfinite(values)]
    if values.size == 0:
        raise ValueError("cell contains no valid DEM values")
    elevation_range = float(values.max() - values.min())
    # Right-closed bins mean an exact upper boundary remains in the preceding
    # band. A flat cell still has one active band.
    return max(1, int(np.ceil(elevation_range / band_width_m)))


def aggregate_cell(
    dem_values: np.ndarray,
    *,
    band_width_m: float,
    max_bands: int,
) -> SnowBands:
    """Aggregate fine-resolution elevations into VIC elevation bands.

    Bands are anchored at the minimum valid elevation in each cell, matching
    the historical R implementation.  ``precipitation_fraction`` is initialized
    equal to area fraction: VIC later divides it by area fraction, producing a
    precipitation multiplier of one in every active band.
    """
    if band_width_m <= 0:
        raise ValueError("band_width_m must be positive")
    if max_bands < 1:
        raise ValueError("max_bands must be at least one")

    values = np.asarray(dem_values, dtype=np.float64).ravel()
    values = values[np.isfinite(values)]
    if values.size == 0:
        raise ValueError("cell contains no valid DEM values")

    minimum = float(values.min())
    indices = np.floor((values - minimum) / band_width_m).astype(np.int64)
    # A value exactly at the upper endpoint starts the next interval, matching
    # R cut(..., right=TRUE) only after correcting boundary values.
    on_boundary = (values > minimum) & np.isclose(
        np.mod(values - minimum, band_width_m), 0.0, atol=1e-10
    )
    indices[on_boundary] -= 1

    active = required_band_count(values, band_width_m=band_width_m)
    if active > max_bands:
        raise ValueError(
            f"cell requires {active} bands, exceeding max_bands={max_bands}"
        )

    mean_elevation = float(values.mean())
    # A NetCDF snow_band dimension is global and fixed. Per-cell unused slots
    # therefore cannot literally be deleted. Giving them the cell mean makes
    # VIC's computed Tfactor exactly zero; AreaFract=Pfactor=0 keeps them
    # physically inactive.
    band_elevation = np.full(max_bands, mean_elevation, dtype=np.float64)
    area = np.zeros(max_bands, dtype=np.float64)
    for band in range(active):
        selected = values[indices == band]
        band_elevation[band] = selected.mean()
        area[band] = selected.size / values.size

    return SnowBands(
        elevation=band_elevation,
        area_fraction=area,
        precipitation_fraction=area.copy(),
        mean_elevation=mean_elevation,
        active_bands=active,
    )


def validate_active_cell(
    bands: SnowBands, *, tolerance: float = 1e-10
) -> None:
    """Raise ``ValueError`` when an active-cell result violates VIC invariants."""
    if not 1 <= bands.active_bands <= bands.area_fraction.size:
        raise ValueError("invalid active band count")
    if np.any(bands.area_fraction < 0):
        raise ValueError("negative area fraction")
    if np.any(bands.precipitation_fraction < 0):
        raise ValueError("negative precipitation fraction")
    if not np.isclose(bands.area_fraction.sum(), 1.0, atol=tolerance):
        raise ValueError("area fractions do not sum to one")
    if not np.isclose(
        bands.precipitation_fraction.sum(), 1.0, atol=tolerance
    ):
        raise ValueError("precipitation fractions do not sum to one")
    weighted = float(np.sum(bands.elevation * bands.area_fraction))
    if not np.isclose(weighted, bands.mean_elevation, atol=tolerance):
        raise ValueError("weighted band elevation differs from cell mean")
    if np.any(bands.area_fraction[bands.active_bands :] != 0):
        raise ValueError("inactive bands have non-zero area")
    if np.any(bands.precipitation_fraction[bands.active_bands :] != 0):
        raise ValueError("inactive bands have non-zero precipitation")
