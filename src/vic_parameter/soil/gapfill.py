"""Explicit FAO/WISE texture fallback for SoilGrids continuous-Cosby tiles."""

from __future__ import annotations

import numpy as np
from scipy.ndimage import distance_transform_edt
import xarray as xr

from .cosby import continuous_cosby_1984
from .soilgrids import close_texture_fractions


FILLABLE_VARIABLES = (
    "cosby_b", "expt", "Ksat", "porosity", "phi_s", "theta_fc", "theta_wp",
    "bubble", "quartz", "sand_percent", "silt_percent", "clay_percent",
    "bulk_density", "Wfc_FRACT", "Wpwp_FRACT", "Wcr_FRACT",
    "resid_moist",
)


def _continuous_fallback(fao_wise: xr.Dataset) -> dict[str, np.ndarray]:
    sand, silt, clay, _ = close_texture_fractions(
        np.asarray(fao_wise["sand"], dtype=np.float64),
        np.asarray(fao_wise["silt"], dtype=np.float64),
        np.asarray(fao_wise["clay"], dtype=np.float64),
    )
    fields = continuous_cosby_1984(sand, silt, clay)
    fields.update(
        {
            "sand_percent": sand,
            "silt_percent": silt,
            "clay_percent": clay,
            "bulk_density": np.asarray(fao_wise["bulk_density"], dtype=np.float64),
        }
    )
    fields["Wfc_FRACT"] = fields["theta_fc"] / fields["porosity"]
    fields["Wpwp_FRACT"] = fields["theta_wp"] / fields["porosity"]
    fields["Wcr_FRACT"] = 0.7 * fields["theta_fc"] / fields["porosity"]
    return fields


def fill_soilgrids_from_fao_wise(
    soilgrids: xr.Dataset,
    fao_wise: xr.Dataset,
    *,
    coordinate_tolerance: float = 1e-6,
    maximum_nearest_distance_degrees: float = 0.0,
) -> xr.Dataset:
    """Fill active SoilGrids gaps from FAO/WISE texture with explicit provenance."""
    texture_names = ("sand", "silt", "clay", "bulk_density")
    prepared = fao_wise.copy(deep=True)
    nearest_distance = np.full(np.asarray(fao_wise["sand"]).shape, np.nan)
    if maximum_nearest_distance_degrees > 0:
        lat_differences = np.abs(np.diff(np.asarray(fao_wise.lat)))
        lon_differences = np.abs(np.diff(np.asarray(fao_wise.lon)))
        if not lat_differences.size and not lon_differences.size:
            raise ValueError("Nearest fill needs at least two spatial coordinates")
        lat_step = float(np.median(lat_differences)) if lat_differences.size else float(np.median(lon_differences))
        lon_step = float(np.median(lon_differences)) if lon_differences.size else float(np.median(lat_differences))
        for layer in range(fao_wise.sizes["nlayer"]):
            valid = np.logical_and.reduce(
                [np.isfinite(np.asarray(fao_wise[name])[layer]) for name in texture_names]
            )
            if not np.any(valid):
                continue
            distance, indices = distance_transform_edt(
                ~valid, sampling=(lat_step, lon_step), return_indices=True
            )
            accepted = (~valid) & (distance <= maximum_nearest_distance_degrees)
            for name in texture_names:
                values = np.asarray(prepared[name])[layer]
                source = np.asarray(fao_wise[name])[layer]
                values[accepted] = source[indices[0][accepted], indices[1][accepted]]
            nearest_distance[layer] = np.where(valid, 0.0, np.where(accepted, distance, np.nan))
    else:
        direct = np.logical_and.reduce(
            [np.isfinite(np.asarray(fao_wise[name])) for name in texture_names]
        )
        nearest_distance[direct] = 0.0
    prepared["fao_texture_nearest_distance_degrees"] = xr.DataArray(
        nearest_distance,
        dims=("nlayer", "lat", "lon"),
        coords={"nlayer": fao_wise.nlayer, "lat": fao_wise.lat, "lon": fao_wise.lon},
    )
    aligned = prepared.sel(
        lat=soilgrids.lat,
        lon=soilgrids.lon,
        method="nearest",
        tolerance=coordinate_tolerance,
    )
    active_2d = np.asarray(aligned["active_mask"], dtype=bool)
    active = np.broadcast_to(active_2d, np.asarray(soilgrids["Ksat"]).shape)
    fallback = _continuous_fallback(aligned)
    fallback_distance = np.asarray(aligned["fao_texture_nearest_distance_degrees"])
    primary_texture_names = ("sand_percent", "silt_percent", "clay_percent", "bulk_density")
    primary_valid = active & np.logical_and.reduce(
        [np.isfinite(np.asarray(soilgrids[name])) for name in primary_texture_names]
    )
    fallback_valid = active & ~primary_valid & np.isfinite(fallback["Ksat"])

    output = soilgrids.copy(deep=True)
    for name in FILLABLE_VARIABLES:
        primary = np.asarray(soilgrids[name], dtype=np.float64)
        output[name] = xr.DataArray(
            np.where(fallback_valid, fallback[name], primary),
            dims=("depth", "lat", "lon"),
            coords={"depth": soilgrids.depth, "lat": soilgrids.lat, "lon": soilgrids.lon},
        )

    source_flag = np.zeros(active.shape, dtype=np.uint8)
    source_flag[active & primary_valid] = 1
    source_flag[fallback_valid & (fallback_distance == 0)] = 2
    source_flag[fallback_valid & (fallback_distance > 0)] = 3
    source_flag[active & ~primary_valid & ~fallback_valid] = 4
    profile_flag = np.zeros(active.shape, dtype=np.uint8)
    profile_flag[primary_valid] = 1
    profile_flag[fallback_valid] = 2
    output["soil_parameter_source_flag"] = xr.DataArray(
        source_flag,
        dims=("depth", "lat", "lon"),
        coords={"depth": soilgrids.depth, "lat": soilgrids.lat, "lon": soilgrids.lon},
        attrs={
            "flag_values": np.array([0, 1, 2, 3, 4], dtype=np.uint8),
            "flag_meanings": (
                "inactive soilgrids_continuous_cosby "
                "fao_wise_texture_direct_continuous_cosby "
                "fao_wise_texture_nearest_continuous_cosby unresolved_active"
            ),
        },
    )
    output["soil_profile_source_flag"] = xr.DataArray(
        profile_flag,
        dims=("depth", "lat", "lon"),
        coords={"depth": soilgrids.depth, "lat": soilgrids.lat, "lon": soilgrids.lon},
        attrs={
            "flag_values": np.array([0, 1, 2], dtype=np.uint8),
            "flag_meanings": "inactive_or_unresolved independent_soilgrids_depth copied_fao_subsoil",
        },
    )
    output["active_mask"] = xr.DataArray(
        active_2d.astype(np.uint8), dims=("lat", "lon"),
        coords={"lat": soilgrids.lat, "lon": soilgrids.lon},
    )
    output["gapfill_distance_degrees"] = xr.DataArray(
        np.where(fallback_valid, fallback_distance, np.nan),
        dims=("depth", "lat", "lon"),
        coords={"depth": soilgrids.depth, "lat": soilgrids.lat, "lon": soilgrids.lon},
    )
    output.attrs.update(
        {
            "product_stage": "soilgrids2_continuous_cosby_fao_wise_fallback_pilot",
            "not_a_complete_vic_parameter_file": "true",
            "gapfill_policy": (
                "FAO/WISE texture passed through continuous Cosby; no archived hydraulic lookup copied"
            ),
            "fallback_Wcr_multiplier": 0.7,
            "maximum_nearest_fallback_distance_degrees": maximum_nearest_distance_degrees,
            "third_layer_warning": (
                "FAO/WISE fallback copies subsoil texture into target 1-2 m layer; see profile flag"
            ),
        }
    )
    return output


def audit_gapfill(dataset: xr.Dataset) -> dict[str, object]:
    flags = np.asarray(dataset["soil_parameter_source_flag"])
    final_semantics = "final_gapfill_policy" in dataset.attrs
    active = np.asarray(dataset["active_mask"], dtype=bool)
    active_3d = np.broadcast_to(active, flags.shape)
    counts = {
        "soilgrids": int(np.count_nonzero(flags == 1)),
        "fao_wise_texture_direct": int(np.count_nonzero(flags == 2)),
        "fao_wise_texture_nearest": int(np.count_nonzero(flags == 3)),
        "historical_nijssen_same_parent": int(np.count_nonzero(flags == 4)) if final_semantics else 0,
        "climate_band_island_coastal_default": int(np.count_nonzero(flags == 5)),
        "unresolved_active": 0 if final_semantics else int(np.count_nonzero(flags == 4)),
        "inactive": int(np.count_nonzero(flags == 0)),
    }
    valid = np.isfinite(np.asarray(dataset["Ksat"]))
    return {
        "schema_version": 1,
        "active_value_count": int(np.count_nonzero(active_3d)),
        "source_counts": counts,
        "active_missing_after_gapfill": int(np.count_nonzero(active_3d & ~valid)),
        "complete_for_active_tile": int(np.count_nonzero(active_3d & ~valid)) == 0,
        "third_layer_fallback_count": int(np.count_nonzero((flags[2] == 2) | (flags[2] == 3))),
        "maximum_gapfill_distance_degrees": (
            float(np.nanmax(dataset["gapfill_distance_degrees"]))
            if np.any(np.isfinite(dataset["gapfill_distance_degrees"])) else None
        ),
    }
