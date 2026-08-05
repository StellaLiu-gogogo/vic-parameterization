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
