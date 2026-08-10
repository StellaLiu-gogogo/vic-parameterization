"""Read common-grid SoilGrids predictors and aggregate PTF fields to 5 arc-minutes."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import rasterio
import xarray as xr

from .soilgrids import build_cosby_intermediate_tile
from .soilgrids_catalog import DEPTH_INTERVALS


PROPERTIES = ("sand", "silt", "clay", "bdod")


def read_predictor_tile(directory: str | Path) -> xr.Dataset:
    """Read the 24 expected GeoTIFFs, requiring an identical regular grid."""
    directory = Path(directory)
    arrays: dict[str, list[np.ndarray]] = {name: [] for name in PROPERTIES}
    reference: tuple[object, ...] | None = None
    x = y = None
    for property_name in PROPERTIES:
        for depth in DEPTH_INTERVALS:
            path = directory / f"{property_name}_{depth}_mean.tif"
            if not path.is_file():
                raise FileNotFoundError(f"Missing SoilGrids predictor: {path}")
            with rasterio.open(path) as source:
                signature = (source.crs, source.transform, source.width, source.height)
                if reference is None:
                    reference = signature
                    x = source.transform.c + (np.arange(source.width) + 0.5) * source.transform.a
                    y = source.transform.f + (np.arange(source.height) + 0.5) * source.transform.e
                elif signature != reference:
                    raise ValueError(f"Predictor grid differs from first raster: {path}")
                band = source.read(1, masked=True).filled(np.nan).astype(np.float64)
                arrays[property_name].append(band)

    assert x is not None and y is not None
    dataset = xr.Dataset(
        {
            name: (("depth", "lat", "lon"), np.stack(values))
            for name, values in arrays.items()
        },
        coords={"depth": np.asarray(DEPTH_INTERVALS), "lat": y, "lon": x},
    )
    if dataset.lat.values[0] > dataset.lat.values[-1]:
        dataset = dataset.isel(lat=slice(None, None, -1))
    dataset.attrs["source_directory"] = str(directory.resolve())
    dataset.attrs["working_grid_note"] = (
        "SoilGrids VRT predictors bilinearly reprojected to a common 1/480-degree grid"
    )
    return dataset


def _weighted_block_mean(values: np.ndarray, latitudes: np.ndarray, factor: int) -> np.ndarray:
    depth, height, width = values.shape
    if height % factor or width % factor:
        raise ValueError("Input dimensions must be divisible by aggregation factor")
    reshaped = values.reshape(depth, height // factor, factor, width // factor, factor)
    weights = np.cos(np.deg2rad(latitudes)).reshape(1, height // factor, factor, 1, 1)
    valid_weights = np.where(np.isfinite(reshaped), weights, 0.0)
    numerator = np.nansum(reshaped * valid_weights, axis=(2, 4))
    denominator = np.sum(valid_weights, axis=(2, 4))
    return np.divide(
        numerator,
        denominator,
        out=np.full_like(numerator, np.nan),
        where=denominator > 0,
    )


def aggregate_cosby_to_5min(
    native_ptf: xr.Dataset,
    *,
    factor: int = 40,
    minimum_coverage: float = 0.5,
) -> xr.Dataset:
    """Area-average PTF outputs and retain Ksat scaling alternatives."""
    lat = np.asarray(native_ptf.lat, dtype=np.float64)
    lon = np.asarray(native_ptf.lon, dtype=np.float64)
    if native_ptf.sizes["lat"] % factor or native_ptf.sizes["lon"] % factor:
        raise ValueError("Native tile does not close exactly onto the target grid")
    target_lat = lat.reshape(-1, factor).mean(axis=1)
    target_lon = lon.reshape(-1, factor).mean(axis=1)
    coords = {"depth": native_ptf.depth, "lat": target_lat, "lon": target_lon}
    output: dict[str, xr.DataArray] = {}

    for name, variable in native_ptf.data_vars.items():
        if variable.dims != ("depth", "lat", "lon"):
            continue
        values = np.asarray(variable, dtype=np.float64)
        coverage = np.isfinite(values).reshape(
            values.shape[0], values.shape[1] // factor, factor,
            values.shape[2] // factor, factor,
        ).mean(axis=(2, 4))
        mean = _weighted_block_mean(values, lat, factor)
        mean[coverage < minimum_coverage] = np.nan
        output[name] = xr.DataArray(mean, dims=("depth", "lat", "lon"), coords=coords)
        output[f"{name}_valid_fraction"] = xr.DataArray(
            coverage, dims=("depth", "lat", "lon"), coords=coords
        )

    ksat = np.asarray(native_ptf["Ksat"], dtype=np.float64)
    positive = np.where(ksat > 0, ksat, np.nan)
    output["Ksat_geometric"] = xr.DataArray(
        np.exp(_weighted_block_mean(np.log(positive), lat, factor)),
        dims=("depth", "lat", "lon"), coords=coords,
    )
    output["Ksat_harmonic"] = xr.DataArray(
        1.0 / _weighted_block_mean(1.0 / positive, lat, factor),
        dims=("depth", "lat", "lon"), coords=coords,
    )
    low_coverage = np.asarray(output["Ksat_valid_fraction"]) < minimum_coverage
    output["Ksat_geometric"] = output["Ksat_geometric"].where(~low_coverage)
    output["Ksat_harmonic"] = output["Ksat_harmonic"].where(~low_coverage)
    result = xr.Dataset(output)
    result.attrs.update(native_ptf.attrs)
    result.attrs.update(
        {
            "product_stage": "soilgrids2_cosby_5min_representative_intermediate",
            "not_a_complete_vic_parameter_file": "true",
            "spatial_aggregation": "cos(latitude)-weighted arithmetic mean after native-grid PTF",
            "aggregation_factor": factor,
            "minimum_valid_subpixel_fraction": minimum_coverage,
            "Ksat_semantic_warning": (
                "Ksat is arithmetic; Ksat_geometric and Ksat_harmonic are retained. "
                "No production choice has been approved."
            ),
        }
    )
    return result


def build_5min_tile(directory: str | Path) -> xr.Dataset:
    predictors = read_predictor_tile(directory)
    native_ptf = build_cosby_intermediate_tile(predictors)
    return aggregate_cosby_to_5min(native_ptf)


def audit_5min_tile(
    dataset: xr.Dataset,
    *,
    active_mask: np.ndarray | None = None,
) -> dict[str, object]:
    shape = np.asarray(dataset["Ksat"]).shape
    if active_mask is None:
        audit_mask = np.ones(shape, dtype=bool)
        active_cell_count = shape[-2] * shape[-1] if len(shape) == 3 else shape[-1]
        mask_scope = "all_tile_cells"
    else:
        active_2d = np.asarray(active_mask, dtype=bool)
        if len(shape) != 3 or active_2d.shape != shape[-2:]:
            raise ValueError("Active mask must match the tile lat/lon dimensions")
        audit_mask = np.broadcast_to(active_2d, shape)
        active_cell_count = int(active_2d.sum())
        mask_scope = "vic_domain_active_cells"
    violations = {
        "porosity_not_above_field_capacity": int(
            np.count_nonzero(audit_mask & (dataset.porosity <= dataset.theta_fc))
        ),
        "field_capacity_not_above_wilting_point": int(
            np.count_nonzero(audit_mask & (dataset.theta_fc <= dataset.theta_wp))
        ),
        "wilting_point_not_above_residual": int(
            np.count_nonzero(audit_mask & (dataset.theta_wp <= dataset.resid_moist))
        ),
        "nonpositive_ksat": int(np.count_nonzero(audit_mask & (dataset.Ksat <= 0))),
    }
    summaries = {}
    for name in ("sand_percent", "silt_percent", "clay_percent", "porosity", "Ksat", "resid_moist"):
        values = np.asarray(dataset[name])
        finite = values[audit_mask & np.isfinite(values)]
        summaries[name] = {
            "valid_count": int(finite.size),
            "missing_count": int(audit_mask.sum() - finite.size),
            "minimum": float(np.min(finite)) if finite.size else None,
            "maximum": float(np.max(finite)) if finite.size else None,
            "mean": float(np.mean(finite)) if finite.size else None,
        }
    coverage = np.asarray(dataset["Ksat_valid_fraction"], dtype=np.float64)
    finite_coverage = coverage[audit_mask & np.isfinite(coverage)]
    arithmetic = np.asarray(dataset["Ksat"], dtype=np.float64)
    aggregation_sensitivity = {}
    for name in ("Ksat_geometric", "Ksat_harmonic"):
        ratio = np.asarray(dataset[name], dtype=np.float64) / arithmetic
        finite = ratio[audit_mask & np.isfinite(ratio)]
        aggregation_sensitivity[f"{name}_over_arithmetic"] = {
            "minimum": float(np.min(finite)) if finite.size else None,
            "mean": float(np.mean(finite)) if finite.size else None,
            "maximum": float(np.max(finite)) if finite.size else None,
        }
    structural_ok = dataset.sizes.get("depth") == 3
    ksat_valid_count = summaries["Ksat"]["valid_count"]
    target_count = int(audit_mask.sum())
    valid_fraction = ksat_valid_count / target_count if target_count else 0.0
    physical_ok = not any(violations.values())
    if ksat_valid_count == 0:
        completeness_status = "empty_no_valid_soilgrids_support"
    elif valid_fraction < 0.5:
        completeness_status = "severely_incomplete_needs_gapfill"
    elif valid_fraction < 1.0:
        completeness_status = "incomplete_needs_gapfill"
    else:
        completeness_status = "complete_for_tile"
    return {
        "schema_version": 1,
        "mask_scope": mask_scope,
        "active_cell_count": active_cell_count,
        "structural_ok": structural_ok,
        "scientific_ok": structural_ok and physical_ok and ksat_valid_count > 0,
        "complete_for_tile": completeness_status == "complete_for_tile",
        "completeness_status": completeness_status,
        "target_value_count": target_count,
        "valid_value_fraction": valid_fraction,
        "dimensions": dict(dataset.sizes),
        "physical_violations": violations,
        "summaries": summaries,
        "Ksat_valid_fraction": {
            "minimum": float(np.min(finite_coverage)) if finite_coverage.size else None,
            "mean": float(np.mean(finite_coverage)) if finite_coverage.size else None,
            "maximum": float(np.max(finite_coverage)) if finite_coverage.size else None,
        },
        "Ksat_aggregation_sensitivity": aggregation_sensitivity,
    }
