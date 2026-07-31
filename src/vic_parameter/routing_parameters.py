"""Propagation parameters shared by alternative VIC routing topologies.

The defaults reproduce the numerical conventions of ``strict_generation``.
Keeping this code independent of topology construction lets a HydroSHEDS 30 s
topology and a 5 minute DEM topology be compared with identical propagation
physics.
"""

from __future__ import annotations

import numpy as np

EARTH_RADIUS_M = 6_371_000.0
FLOAT_FILL = 1.0e20


def haversine(lon1, lat1, lon2, lat2) -> np.ndarray:
    lon1, lat1, lon2, lat2 = np.broadcast_arrays(
        *[np.asarray(v, dtype=np.float64) for v in (lon1, lat1, lon2, lat2)]
    )
    dlon = np.deg2rad(lon2 - lon1)
    dlat = np.deg2rad(lat2 - lat1)
    a = (
        np.sin(dlat / 2.0) ** 2
        + np.cos(np.deg2rad(lat1))
        * np.cos(np.deg2rad(lat2))
        * np.sin(dlon / 2.0) ** 2
    )
    return EARTH_RADIUS_M * 2.0 * np.arcsin(np.sqrt(a))


def grid_metrics(latitude: np.ndarray, longitude: np.ndarray):
    """Return strict-workflow zonal, meridional, diagonal distance and area."""
    lat = np.asarray(latitude, dtype=np.float64)
    lon = np.asarray(longitude, dtype=np.float64)
    if lat.ndim != 1 or lon.ndim != 1 or min(lat.size, lon.size) < 2:
        raise ValueError("latitude and longitude must be 1-D with >=2 elements")
    dlat, dlon = lat[1] - lat[0], lon[1] - lon[0]
    zero = np.zeros_like(lat)
    zonal = haversine(zero, lat, zero + dlon, lat)
    meridional = haversine(zero, lat, zero, lat + dlat)
    diagonal = haversine(zero, lat, zero + dlon, lat + dlat)
    return zonal, meridional, diagonal, zonal * meridional


def link_distances(
    downstream_id: np.ndarray,
    downstream: np.ndarray,
    latitude: np.ndarray,
    longitude: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Derive strict D8 cell distance and cell area from an ID topology.

    Active IDs must be the strict one-based row-major IDs. Links must be a D8
    neighbour (periodic longitude is supported) or a self-link. As in the old
    generator, self-links receive zonal cell width rather than zero distance.
    """
    ids = np.ma.filled(downstream_id, -1).astype(np.int64)
    targets = np.ma.filled(downstream, -1).astype(np.int64)
    if ids.shape != targets.shape or ids.shape != (len(latitude), len(longitude)):
        raise ValueError("topology and coordinate shapes differ")
    nlat, nlon = ids.shape
    active = ids > 0
    expected = (
        np.arange(nlat, dtype=np.int64)[:, None] * nlon
        + np.arange(nlon, dtype=np.int64)[None, :]
        + 1
    )
    if np.any(ids[active] != expected[active]):
        raise ValueError("active downstream_id is not one-based row-major")
    target_flat = targets[active] - 1
    if np.any(target_flat < 0) or np.any(target_flat >= nlat * nlon):
        raise ValueError("active cell has an invalid downstream ID")
    tr, tc = target_flat // nlon, target_flat % nlon
    ar, ac = np.where(active)
    if np.any(ids[tr, tc] != targets[active]):
        raise ValueError("downstream target is not active")
    dr = tr - ar
    dc_raw = tc - ac
    dc = np.where(dc_raw == nlon - 1, -1, np.where(dc_raw == -(nlon - 1), 1, dc_raw))
    self_link = (dr == 0) & (dc == 0)
    cardinal_ns = (np.abs(dr) == 1) & (dc == 0)
    cardinal_ew = (dr == 0) & (np.abs(dc) == 1)
    diagonal_link = (np.abs(dr) == 1) & (np.abs(dc) == 1)
    if np.any(~(self_link | cardinal_ns | cardinal_ew | diagonal_link)):
        raise ValueError("topology contains a non-D8 coarse-grid link")
    zonal, meridional, diagonal, area_by_lat = grid_metrics(latitude, longitude)
    distance_active = np.empty(ar.size, dtype=np.float64)
    distance_active[self_link | cardinal_ew] = zonal[ar[self_link | cardinal_ew]]
    distance_active[cardinal_ns] = meridional[ar[cardinal_ns]]
    distance_active[diagonal_link] = diagonal[ar[diagonal_link]]
    distance = np.full(ids.shape, FLOAT_FILL, dtype=np.float64)
    area = np.full(ids.shape, FLOAT_FILL, dtype=np.float64)
    distance[active] = distance_active
    area[active] = area_by_lat[ar]
    return distance, area


def time_to_peak(
    distance: np.ndarray,
    slope: np.ndarray,
    *,
    slope_floor: float = 1.0e-5,
    min_tp: float = 1000.0,
    zero_only: bool = False,
) -> np.ndarray:
    """Kirpich/SCS time to peak used by strict generation.

    ``zero_only=True`` reproduces the historical strict file exactly: only
    slope == 0 is replaced. The safer candidate applies the floor to every
    slope below it.
    """
    distance = np.asarray(distance, dtype=np.float64)
    slope = np.asarray(slope, dtype=np.float64)
    if distance.shape != slope.shape or slope_floor <= 0 or min_tp <= 0:
        raise ValueError("invalid distance/slope/floor/min_tp")
    if np.any(~np.isfinite(slope)) or np.any(slope < 0):
        raise ValueError("slope must be finite and non-negative")
    effective = slope.copy()
    if zero_only:
        effective[effective == 0] = slope_floor
    else:
        effective = np.maximum(effective, slope_floor)
    tc = 0.01947 * distance**0.77 / effective**0.385
    tc = np.maximum(tc, min_tp / 60.0)
    duration = np.minimum(0.133 * tc, 0.17 * tc)
    return np.maximum((duration / 2.0 + 0.6 * tc) * 60.0, min_tp)


def runoff_unit_hydrograph(times, tp, uh_x, uh_y) -> np.ndarray:
    """Return normalized SCS UH as ``(time, cell)``."""
    times, tp = np.asarray(times, float), np.asarray(tp, float)
    values = np.stack(
        [np.interp(t / tp, uh_x, uh_y, left=uh_y[0], right=uh_y[-1]) for t in times]
    )
    total = values.sum(axis=0)
    if np.any(total <= 0):
        raise ValueError("SCS UH has zero discrete normalization")
    return values / total


def inflow_unit_hydrograph(
    times, distance, *, velocity: float = 1.0, diffusion: float = 2000.0
) -> np.ndarray:
    """Return normalized strict Green-function river UH as ``(time, cell)``."""
    times, distance = np.asarray(times, float), np.asarray(distance, float)
    values = np.zeros((times.size, distance.size), dtype=np.float64)
    for i, t in enumerate(times):
        if t:
            exponent = (velocity * t - distance) ** 2 / (4 * diffusion * t)
            coefficient = distance / (2 * t * np.sqrt(np.pi * t * diffusion))
            values[i] = coefficient * np.exp(-exponent)
    total = values.sum(axis=0)
    if np.any(total <= 0):
        raise ValueError("river UH has zero discrete normalization")
    return values / total
