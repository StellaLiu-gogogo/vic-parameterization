"""Factorial comparison of continuous and archived class-lookup Cosby PTFs."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import xarray as xr

from .cosby import remap_depth_intervals
from .legacy_texture import lookup_texture_membership
from .soilgrids import (
    SOILGRIDS_DEPTH_BOUNDS_M,
    VIC_TARGET_DEPTH_BOUNDS_M,
    close_texture_fractions,
    decode_texture_g_per_kg,
)
from .soilgrids_tiles import aggregate_cosby_to_5min, build_5min_tile, read_predictor_tile
from .usda_texture import classify_usda_membership


def build_lookup_5min_tile(directory: str | Path) -> xr.Dataset:
    """Apply the archived 11-row lookup to SoilGrids texture before 5′ aggregation."""
    predictors = read_predictor_tile(directory)
    sand, silt, clay, _ = close_texture_fractions(
        decode_texture_g_per_kg(predictors.sand),
        decode_texture_g_per_kg(predictors.silt),
        decode_texture_g_per_kg(predictors.clay),
    )
    membership = classify_usda_membership(sand, clay)
    lookup = lookup_texture_membership(membership)
    lookup["sand_percent"] = sand
    lookup["silt_percent"] = silt
    lookup["clay_percent"] = clay

    coords = {
        "depth": np.arange(3),
        "lat": predictors.lat,
        "lon": predictors.lon,
    }
    remapped = {
        name: xr.DataArray(
            remap_depth_intervals(
                values,
                SOILGRIDS_DEPTH_BOUNDS_M,
                VIC_TARGET_DEPTH_BOUNDS_M,
                axis=0,
            ),
            dims=("depth", "lat", "lon"),
            coords=coords,
        )
        for name, values in lookup.items()
    }
    native = xr.Dataset(remapped)
    native.attrs.update(
        {
            "product_stage": "soilgrids2_archived_cosby11_lookup_native_ptf",
            "not_a_complete_vic_parameter_file": "true",
            "source_dataset": "SoilGrids 2.0 250m",
            "transfer_function": "archived 11-row Cosby texture-class lookup",
            "silt_policy": "strict_missing",
        }
    )
    output = aggregate_cosby_to_5min(native)
    output.attrs["product_stage"] = "soilgrids2_archived_cosby11_lookup_5min_factorial"
    output.attrs["transfer_function"] = "archived 11-row Cosby texture-class lookup"
    return output


def _statistics(reference: np.ndarray, candidate: np.ndarray) -> dict[str, object]:
    valid = np.isfinite(reference) & np.isfinite(candidate)
    difference = candidate[valid] - reference[valid]
    if not difference.size:
        return {"count": 0, "bias": None, "mae": None, "rmse": None}
    return {
        "count": int(difference.size),
        "bias": float(np.mean(difference)),
        "mae": float(np.mean(np.abs(difference))),
        "rmse": float(np.sqrt(np.mean(difference**2))),
    }


def compare_ptfs(continuous: xr.Dataset, lookup: xr.Dataset) -> dict[str, object]:
    """Compare lookup minus continuous PTF on an otherwise identical workflow."""
    variables = {}
    for name in ("Ksat", "porosity", "theta_fc", "theta_wp", "cosby_b", "expt"):
        reference = np.asarray(continuous[name], dtype=np.float64)
        candidate = np.asarray(lookup[name], dtype=np.float64)
        variables[name] = {
            "all_layers": _statistics(reference, candidate),
            "by_layer": [
                {"layer_index": layer, **_statistics(reference[layer], candidate[layer])}
                for layer in range(reference.shape[0])
            ],
        }
    silt = np.asarray(lookup["silt_membership"], dtype=np.float64)
    class_count = np.asarray(lookup["hydraulic_class_count"], dtype=np.float64)
    return {
        "schema_version": 1,
        "factorial_contrast": "archived_11_class_lookup minus continuous_Cosby",
        "controlled_components": [
            "SoilGrids predictor files",
            "texture closure",
            "working grid",
            "vertical remapping",
            "spatial aggregation",
        ],
        "variables": variables,
        "silt_membership_fraction_mean": float(np.nanmean(silt)),
        "cells_with_any_silt_membership": int(np.count_nonzero(silt > 0)),
        "cells_without_hydraulic_class": int(np.count_nonzero(class_count == 0)),
    }


def build_factorial(directory: str | Path) -> tuple[xr.Dataset, xr.Dataset, dict[str, object]]:
    continuous = build_5min_tile(directory)
    lookup = build_lookup_5min_tile(directory)
    return continuous, lookup, compare_ptfs(continuous, lookup)
