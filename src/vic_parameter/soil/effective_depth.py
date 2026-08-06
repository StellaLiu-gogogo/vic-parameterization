"""Attach auditable Nijssen effective-storage depth to soil candidate tiles."""

from __future__ import annotations

import numpy as np
from scipy.spatial import cKDTree
import xarray as xr

from .historical import map_nijssen_effective_depth


EARTH_RADIUS_KM = 6371.0088


def _unit_sphere(latitude: np.ndarray, longitude: np.ndarray) -> np.ndarray:
    lat = np.deg2rad(np.asarray(latitude, dtype=np.float64))
    lon = np.deg2rad(np.asarray(longitude, dtype=np.float64))
    return np.column_stack(
        (np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat))
    )


def attach_nijssen_effective_depth(
    tile: xr.Dataset,
    rows: np.ndarray,
    *,
    maximum_nearest_distance_km: float = 150.0,
    prior_layer_1_m: float = 0.3,
    prior_layer_2_m: float = 0.7,
) -> xr.Dataset:
    """Return a new tile with model-effective depth and explicit provenance."""
    if "porosity" not in tile or tile["porosity"].dims != ("depth", "lat", "lon"):
        raise ValueError("Tile must contain porosity(depth, lat, lon)")
    if tile.sizes["depth"] != 3:
        raise ValueError("Tile must contain three VIC hydraulic layers")
    if maximum_nearest_distance_km <= 0:
        raise ValueError("Maximum nearest distance must be positive")
    if prior_layer_1_m <= 0 or prior_layer_2_m <= 0:
        raise ValueError("Prior layer depths must be positive")

    soil_depth, source_present = map_nijssen_effective_depth(
        rows,
        np.asarray(tile.lat),
        np.asarray(tile.lon),
        np.asarray(tile["porosity"].isel(depth=-1)),
    )
    porosity = np.asarray(tile["porosity"].isel(depth=-1), dtype=np.float64)
    finite = np.isfinite(porosity)
    soil_depth[:2, ~finite] = np.nan
    source_class = np.zeros(source_present.shape, dtype=np.int8)
    source_class[source_present & finite] = 1
    nearest_distance = np.full(source_present.shape, np.nan, dtype=np.float64)

    needs_fill = ~source_present & finite
    if np.any(needs_fill):
        lat2d, lon2d = np.meshgrid(np.asarray(tile.lat), np.asarray(tile.lon), indexing="ij")
        chord, source_index = cKDTree(_unit_sphere(rows["lat"], rows["lon"])).query(
            _unit_sphere(lat2d[needs_fill], lon2d[needs_fill])
        )
        distance_km = 2.0 * EARTH_RADIUS_KM * np.arcsin(np.minimum(chord / 2.0, 1.0))
        nearest_distance[needs_fill] = distance_km
        use_nearest = distance_km <= maximum_nearest_distance_km
        fill_y, fill_x = np.where(needs_fill)
        near_y, near_x = fill_y[use_nearest], fill_x[use_nearest]
        far_y, far_x = fill_y[~use_nearest], fill_x[~use_nearest]
        soil_depth[0, near_y, near_x] = rows["depth[1]"][source_index[use_nearest]]
        soil_depth[1, near_y, near_x] = rows["depth[2]"][source_index[use_nearest]]
        source_class[near_y, near_x] = 2
        soil_depth[0, far_y, far_x] = prior_layer_1_m
        soil_depth[1, far_y, far_x] = prior_layer_2_m
        source_class[far_y, far_x] = 3

    # The third layer is a storage-equivalent layer for every finite target cell.
    soil_depth[2] = np.where(finite, 0.1 / porosity, np.nan)
    output = tile.copy()
    output["soil_depth"] = xr.DataArray(
        soil_depth,
        dims=("nlayer", "lat", "lon"),
        coords={"nlayer": np.arange(1, 4, dtype=np.int16), "lat": tile.lat, "lon": tile.lon},
        attrs={
            "long_name": "VIC model-effective soil layer thickness",
            "units": "m",
            "observation_based": "false",
            "physical_interpretation": "calibratable effective storage depth; not depth to bedrock",
            "layer_1_2_source": (
                "historical parent; nearest historical cell within 150 km; "
                "otherwise explicit uncalibrated prior"
            ),
            "layer_3_rule": "100 mm saturated storage divided by target bottom-layer porosity",
        },
    )
    output["soil_depth_source_class"] = xr.DataArray(
        source_class,
        dims=("lat", "lon"),
        coords={"lat": tile.lat, "lon": tile.lon},
        attrs={
            "long_name": "source class for VIC effective soil depth",
            "flag_values": np.array([0, 1, 2, 3], dtype=np.int8),
            "flag_meanings": "unassigned historical_parent historical_nearest uncalibrated_prior",
        },
    )
    output["soil_depth_nearest_distance_km"] = xr.DataArray(
        nearest_distance,
        dims=("lat", "lon"),
        coords={"lat": tile.lat, "lon": tile.lon},
        attrs={
            "long_name": "distance to nearest historical cell when parent is unavailable",
            "units": "km",
        },
    )
    output.attrs.update(
        {
            "soil_depth_method": "nijssen_effective_storage_depth",
            "soil_depth_observation_based": "false",
            "soil_depth_calibratable_layer": "2",
            "soil_depth_bedrock_interpretation": "none",
            "soil_depth_maximum_nearest_distance_km": maximum_nearest_distance_km,
            "soil_depth_uncalibrated_prior_layer_1_m": prior_layer_1_m,
            "soil_depth_uncalibrated_prior_layer_2_m": prior_layer_2_m,
        }
    )
    return output


def audit_nijssen_effective_depth(tile: xr.Dataset) -> dict[str, object]:
    """Validate depth semantics, source coverage, and 100-mm closure."""
    required = {"soil_depth", "soil_depth_source_class", "soil_depth_nearest_distance_km", "porosity"}
    missing = sorted(required - set(tile.variables))
    errors: list[str] = []
    if missing:
        return {"schema_version": 1, "ok": False, "errors": [f"missing:{name}" for name in missing]}
    if tile.attrs.get("soil_depth_observation_based") != "false":
        errors.append("soil_depth_must_be_declared_non_observation_based")
    if tile["soil_depth"].attrs.get("physical_interpretation") != (
        "calibratable effective storage depth; not depth to bedrock"
    ):
        errors.append("soil_depth_physical_interpretation_missing_or_ambiguous")

    source_class = np.asarray(tile["soil_depth_source_class"], dtype=np.int8)
    depth = np.asarray(tile["soil_depth"], dtype=np.float64)
    porosity = np.asarray(tile["porosity"].isel(depth=-1), dtype=np.float64)
    closure = depth[2] * porosity * 1000.0
    valid = (source_class > 0) & np.isfinite(porosity)
    closure_error = np.abs(closure[valid] - 100.0)
    if closure_error.size and float(np.max(closure_error)) > 1e-6:
        errors.append("bottom_layer_saturated_storage_not_100_mm")
    if np.any(np.isfinite(depth[:, source_class == 0])):
        errors.append("depth_assigned_without_source_class")
    if np.any(depth[:, source_class > 0] <= 0):
        errors.append("nonpositive_effective_depth")
    distances = np.asarray(tile["soil_depth_nearest_distance_km"], dtype=np.float64)
    threshold = float(tile.attrs.get("soil_depth_maximum_nearest_distance_km", np.nan))
    if np.any((source_class == 2) & (~np.isfinite(distances) | (distances > threshold))):
        errors.append("historical_nearest_exceeds_distance_threshold")
    if np.any((source_class == 3) & (~np.isfinite(distances) | (distances <= threshold))):
        errors.append("uncalibrated_prior_used_inside_nearest_threshold")

    return {
        "schema_version": 1,
        "ok": not errors,
        "errors": errors,
        "cell_count": int(source_class.size),
        "source_counts": {
            "unassigned": int(np.sum(source_class == 0)),
            "historical_parent": int(np.sum(source_class == 1)),
            "historical_nearest": int(np.sum(source_class == 2)),
            "uncalibrated_prior": int(np.sum(source_class == 3)),
        },
        "bottom_storage_valid_count": int(closure_error.size),
        "bottom_storage_max_absolute_error_mm": (
            float(np.max(closure_error)) if closure_error.size else None
        ),
    }
