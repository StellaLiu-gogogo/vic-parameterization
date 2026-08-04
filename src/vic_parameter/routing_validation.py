"""Numerical primitives for fair routing topology validation."""

from __future__ import annotations

from collections import deque

import numpy as np


EARTH_RADIUS_KM = 6371.0


def accumulate_upstream_area(
    downstream_index: np.ndarray, cell_area_km2: np.ndarray
) -> np.ndarray:
    """Accumulate cell area through an acyclic single-downstream graph.

    Self-links are terminals and do not contribute to their own area twice.
    A non-self cycle is rejected because accumulated area would be undefined.
    """
    downstream = np.asarray(downstream_index, dtype=np.int64)
    area = np.asarray(cell_area_km2, dtype=np.float64)
    if downstream.ndim != 1 or area.shape != downstream.shape:
        raise ValueError("downstream and area must be matching 1-D arrays")
    if np.any((downstream < 0) | (downstream >= downstream.size)):
        raise ValueError("downstream index outside graph")
    if np.any(~np.isfinite(area) | (area <= 0)):
        raise ValueError("cell areas must be finite and positive")

    nonself = downstream != np.arange(downstream.size)
    indegree = np.bincount(downstream[nonself], minlength=downstream.size)
    queue = deque(np.flatnonzero(indegree == 0).tolist())
    accumulated = area.copy()
    processed = 0
    while queue:
        source = queue.popleft()
        processed += 1
        target = int(downstream[source])
        if target == source:
            continue
        accumulated[target] += accumulated[source]
        indegree[target] -= 1
        if indegree[target] == 0:
            queue.append(target)
    if processed != downstream.size:
        raise ValueError("non-self cycle in routing graph")
    return accumulated


def haversine_km(lon1, lat1, lon2, lat2) -> np.ndarray:
    """Return great-circle distance in kilometres with periodic longitude."""
    lon1, lat1, lon2, lat2 = np.broadcast_arrays(lon1, lat1, lon2, lat2)
    dlon = (lon2 - lon1 + 180.0) % 360.0 - 180.0
    dlat = lat2 - lat1
    dlon = np.deg2rad(dlon)
    dlat = np.deg2rad(dlat)
    lat1 = np.deg2rad(lat1)
    lat2 = np.deg2rad(lat2)
    value = np.sin(dlat / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin(
        dlon / 2
    ) ** 2
    return 2 * EARTH_RADIUS_KM * np.arcsin(np.sqrt(np.minimum(value, 1.0)))


def match_station_to_network(
    station_lon: float,
    station_lat: float,
    observed_area_km2: float,
    cell_lon: np.ndarray,
    cell_lat: np.ndarray,
    upstream_area_km2: np.ndarray,
    *,
    stream_threshold_km2: float,
    search_radius_km: float,
) -> dict[str, float | int | None]:
    """Match a station without using a pre-existing model-cell assignment.

    The nearest stream and the best-area stream are reported separately.  The
    latter minimizes absolute log area error inside the fixed search radius,
    then distance and stable input order.
    """
    lon = np.asarray(cell_lon, dtype=np.float64)
    lat = np.asarray(cell_lat, dtype=np.float64)
    area = np.asarray(upstream_area_km2, dtype=np.float64)
    if lon.ndim != 1 or lon.shape != lat.shape or lon.shape != area.shape:
        raise ValueError("candidate coordinates and area must be matching 1-D")
    if stream_threshold_km2 <= 0 or search_radius_km <= 0:
        raise ValueError("threshold and radius must be positive")
    valid = np.isfinite(area) & (area >= stream_threshold_km2)
    if not valid.any():
        return {"nearest_index": None, "nearest_distance_km": None,
                "matched_index": None, "matched_distance_km": None,
                "matched_area_km2": None, "relative_area_error": None}
    indices = np.flatnonzero(valid)
    distance = haversine_km(station_lon, station_lat, lon[valid], lat[valid])
    nearest_local = int(np.argmin(distance))
    result: dict[str, float | int | None] = {
        "nearest_index": int(indices[nearest_local]),
        "nearest_distance_km": float(distance[nearest_local]),
        "matched_index": None,
        "matched_distance_km": None,
        "matched_area_km2": None,
        "relative_area_error": None,
    }
    nearby = distance <= search_radius_km
    if not nearby.any() or not np.isfinite(observed_area_km2) or observed_area_km2 <= 0:
        return result
    local = np.flatnonzero(nearby)
    score = np.abs(np.log(area[indices[local]] / observed_area_km2))
    order = np.lexsort((indices[local], distance[local], score))
    chosen = int(local[order[0]])
    matched_area = float(area[indices[chosen]])
    result.update(
        matched_index=int(indices[chosen]),
        matched_distance_km=float(distance[chosen]),
        matched_area_km2=matched_area,
        relative_area_error=(matched_area - observed_area_km2) / observed_area_km2,
    )
    return result
