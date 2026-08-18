"""Candidate-L parent-crop canopy footprint utilities."""

from __future__ import annotations

import numpy as np
from scipy.spatial import cKDTree

EARTH_RADIUS_KM = 6371.0088

PROV_INACTIVE = np.uint8(0)
PROV_FORMAL_DYNAMIC = np.uint8(1)
PROV_FORMAL_STATIC_SAME_CELL = np.uint8(2)
PROV_NEAREST_CROP_500KM = np.uint8(3)
PROV_LATITUDE_BAND = np.uint8(4)
PROV_GLOBAL_CROP = np.uint8(5)


def cell_area_km2(lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
    """Return spherical grid-cell area for regular centre coordinates."""
    lat = np.asarray(lat, dtype="float64")
    lon = np.asarray(lon, dtype="float64")
    if lat.ndim != 1 or lon.ndim != 1 or len(lat) < 2 or len(lon) < 2:
        raise ValueError("lat and lon must be one-dimensional with at least two cells")
    dlat = np.deg2rad(float(np.median(np.diff(lat))))
    dlon = np.deg2rad(float(np.median(np.diff(lon))))
    south = np.deg2rad(lat) - abs(dlat) / 2
    north = np.deg2rad(lat) + abs(dlat) / 2
    row = EARTH_RADIUS_KM**2 * abs(dlon) * (np.sin(north) - np.sin(south))
    return np.broadcast_to(row[:, None], (len(lat), len(lon))).copy()


def _xyz(lon: np.ndarray, lat: np.ndarray) -> np.ndarray:
    lon_r = np.deg2rad(lon)
    lat_r = np.deg2rad(lat)
    cos_lat = np.cos(lat_r)
    return np.column_stack(
        (cos_lat * np.cos(lon_r), cos_lat * np.sin(lon_r), np.sin(lat_r))
    )


def _distance_km(chord: np.ndarray) -> np.ndarray:
    return 2 * EARTH_RADIUS_KM * np.arcsin(np.clip(chord / 2, 0, 1))


def extend_crop_month(
    formal_static: np.ndarray,
    target: np.ndarray,
    lat: np.ndarray,
    lon: np.ndarray,
    *,
    neighbor_limit_km: float = 500.0,
    latitude_band_degrees: float = 5.0,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Extend one formal crop climatology slice onto an explicit target mask."""
    values = np.asarray(formal_static, dtype="float32")
    target = np.asarray(target, dtype=bool)
    if values.shape != target.shape or values.shape != (len(lat), len(lon)):
        raise ValueError("field, target, and coordinates have incompatible shapes")
    if neighbor_limit_km <= 0 or latitude_band_degrees <= 0:
        raise ValueError("distance and latitude-band limits must be positive")

    result = np.full(values.shape, np.nan, dtype="float32")
    provenance = np.zeros(values.shape, dtype="uint8")
    distance = np.full(values.shape, np.nan, dtype="float32")
    donors = np.isfinite(values)
    same_cell = target & donors
    result[same_cell] = values[same_cell]
    provenance[same_cell] = PROV_FORMAL_STATIC_SAME_CELL

    missing = target & ~donors
    if donors.any() and missing.any():
        lon2d, lat2d = np.meshgrid(lon, lat)
        donor_flat = np.flatnonzero(donors)
        missing_flat = np.flatnonzero(missing)
        chord, nearest = cKDTree(_xyz(lon2d[donors], lat2d[donors])).query(
            _xyz(lon2d[missing], lat2d[missing]), k=1, workers=-1
        )
        km = _distance_km(chord)
        distance.flat[missing_flat] = km.astype("float32")
        accepted = km <= neighbor_limit_km
        destination = missing_flat[accepted]
        source = donor_flat[nearest[accepted]]
        result.flat[destination] = values.flat[source]
        provenance.flat[destination] = PROV_NEAREST_CROP_500KM

    band_index = np.floor((np.asarray(lat) + 90.0) / latitude_band_degrees).astype(int)
    for band in np.unique(band_index):
        rows = band_index == band
        reference = values[rows][np.isfinite(values[rows])]
        fill = target[rows] & ~np.isfinite(result[rows])
        if reference.size and fill.any():
            band_result = result[rows]
            band_provenance = provenance[rows]
            band_result[fill] = np.float32(np.median(reference))
            band_provenance[fill] = PROV_LATITUDE_BAND
            result[rows] = band_result
            provenance[rows] = band_provenance

    remaining = target & ~np.isfinite(result)
    reference = values[np.isfinite(values)]
    if reference.size:
        result[remaining] = np.float32(np.median(reference))
        provenance[remaining] = PROV_GLOBAL_CROP
    return result, provenance, distance
