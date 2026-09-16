"""Transparent depth-combination rules for the root--regolith experiment."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class EffectiveDepthResult:
    upper_profile_depth_m: np.ndarray
    layer2_depth_m: np.ndarray
    limiting_source: np.ndarray
    root_depth_available: np.ndarray
    shallow_material_overridden: np.ndarray


def combine_root_regolith_depth(
    material_depth_m: np.ndarray,
    root_depth_m: np.ndarray,
    *,
    top_layer_m: float = 0.3,
    minimum_layer2_m: float = 0.3,
    maximum_upper_profile_m: float = 3.0,
) -> EffectiveDepthResult:
    """Combine physical material and apparent root depth for a VIC sensitivity.

    The returned upper-profile depth covers VIC layers 1 and 2. Stocker root
    depth constrains it where available; otherwise Pelletier material thickness
    plus the explicit model maximum provides the fallback. The VIC constraint
    that layer 2 must not be thinner than layer 1 is enforced transparently.

    Limiting-source codes are 1=root depth, 2=material thickness,
    3=model maximum, and 4=minimum-profile override.
    """
    material, root = np.broadcast_arrays(
        np.asarray(material_depth_m, dtype=np.float64),
        np.asarray(root_depth_m, dtype=np.float64),
    )
    if top_layer_m <= 0 or minimum_layer2_m < top_layer_m:
        raise ValueError("Layer 2 minimum must be at least the top-layer thickness")
    minimum_profile = top_layer_m + minimum_layer2_m
    if maximum_upper_profile_m < minimum_profile:
        raise ValueError("Maximum upper profile is below the required minimum")

    material_valid = np.isfinite(material) & (material >= 0)
    root_valid = np.isfinite(root) & (root > 0)
    raw = np.where(root_valid, np.minimum(material, root), material)
    raw = np.minimum(raw, maximum_upper_profile_m)
    raw[~material_valid] = np.nan
    shallow = material_valid & (raw < minimum_profile)
    upper = np.where(shallow, minimum_profile, raw)

    limiter = np.zeros(material.shape, dtype=np.uint8)
    valid = np.isfinite(upper)
    limiter[valid & (material <= maximum_upper_profile_m) & (~root_valid | (material <= root))] = 2
    limiter[valid & root_valid & (root < material) & (root <= maximum_upper_profile_m)] = 1
    limiter[valid & (maximum_upper_profile_m < material) & (~root_valid | (maximum_upper_profile_m < root))] = 3
    limiter[shallow] = 4
    layer2 = upper - top_layer_m
    return EffectiveDepthResult(upper, layer2, limiter, root_valid, shallow)

