"""Numerically recovered rules from the historical global soil product."""

from __future__ import annotations

import numpy as np


def fixed_storage_layer_depth_m(
    porosity: np.ndarray | float,
    *,
    storage_mm: float = 100.0,
) -> np.ndarray:
    """Return layer thickness required for a fixed saturated storage.

    The historical third VIC layer copies layer-2 hydraulic properties and
    chooses its depth so that max_moist is 100 mm.
    """
    values = np.asarray(porosity, dtype=np.float64)
    if storage_mm <= 0:
        raise ValueError("storage_mm must be positive")
    if np.any(np.isfinite(values) & ((values <= 0) | (values >= 1))):
        raise ValueError("Porosity must be within (0, 1)")
    return storage_mm / (1000.0 * values)


def append_fixed_storage_layer(
    two_layer_values: np.ndarray,
    *,
    axis: int = 0,
) -> np.ndarray:
    """Append a third layer by copying the historical subsoil layer."""
    values = np.asarray(two_layer_values)
    if values.shape[axis] != 2:
        raise ValueError("Historical source must contain topsoil and subsoil")
    subsoil = np.take(values, [1], axis=axis)
    return np.concatenate((values, subsoil), axis=axis)


def map_nijssen_effective_depth(
    rows: np.ndarray,
    target_lat: np.ndarray,
    target_lon: np.ndarray,
    bottom_porosity: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Map historical effective depth to nested 5-minute target cells.

    Layers 1 and 2 inherit the containing 0.5-degree Nijssen cell. Layer 3 is
    recomputed from target porosity so its saturated storage remains 100 mm.
    Missing historical parent cells remain missing for explicit gap filling.
    """
    names = set(rows.dtype.names or ())
    required = {"lat", "lon", "depth[1]", "depth[2]"}
    if missing := required - names:
        raise ValueError(f"Historical rows are missing fields: {sorted(missing)}")

    lat = np.asarray(target_lat, dtype=np.float64)
    lon = np.asarray(target_lon, dtype=np.float64)
    porosity = np.asarray(bottom_porosity, dtype=np.float64)
    if lat.ndim != 1 or lon.ndim != 1:
        raise ValueError("Target latitude and longitude must be one-dimensional")
    if porosity.shape != (lat.size, lon.size):
        raise ValueError("Bottom-layer porosity must match the target grid")
    if np.any(np.isfinite(porosity) & ((porosity <= 0) | (porosity >= 1))):
        raise ValueError("Bottom-layer porosity must be within (0, 1)")

    # Integer half-degree parent indices avoid floating-point coordinate joins.
    source_y = np.floor((rows["lat"] + 90.0) * 2.0).astype(np.int16)
    source_x = np.floor((np.mod(rows["lon"] + 180.0, 360.0)) * 2.0).astype(np.int16)
    key = source_y.astype(np.int32) * 720 + source_x.astype(np.int32)
    if np.unique(key).size != key.size:
        raise ValueError("Historical table has duplicate 0.5-degree cells")
    order = np.argsort(key)
    sorted_key = key[order]

    target_y = np.floor((lat + 90.0) * 2.0).astype(np.int16)
    target_x = np.floor(np.mod(lon + 180.0, 360.0) * 2.0).astype(np.int16)
    target_key = target_y[:, None].astype(np.int32) * 720 + target_x[None, :].astype(np.int32)
    positions = np.searchsorted(sorted_key, target_key)
    clipped = np.minimum(positions, sorted_key.size - 1)
    present = (positions < sorted_key.size) & (sorted_key[clipped] == target_key)
    source_index = order[clipped]

    depth = np.full((3, lat.size, lon.size), np.nan, dtype=np.float64)
    for layer in (0, 1):
        values = rows[f"depth[{layer + 1}]"][source_index]
        depth[layer] = np.where(present, values, np.nan)
    depth[2] = np.where(
        present & np.isfinite(porosity),
        fixed_storage_layer_depth_m(porosity),
        np.nan,
    )
    return depth, present
