"""Assemble canonical soil tiles into a complete VIC image-driver parameter file."""

from __future__ import annotations

from pathlib import Path
import shutil

from netCDF4 import Dataset
import numpy as np
import xarray as xr


DIRECT_3D = (
    "expt", "Ksat", "phi_s", "bubble", "quartz", "bulk_density",
    "Wcr_FRACT", "Wpwp_FRACT", "Wfc_FRACT", "resid_moist",
)
DIRECT_2D = ("Ds", "Dsmax", "Ws", "c")
REPLACED_3D = DIRECT_3D + ("depth", "soil_density", "init_moist", "max_moist")
PROVENANCE_3D = (
    "soil_parameter_source_flag", "soil_profile_source_flag",
    "residual_moisture_source_flag", "phi_s_compatibility_flag",
    "gapfill_distance_degrees", "Ksat_valid_fraction",
    "Wcr_FRACT_valid_fraction", "Wpwp_FRACT_valid_fraction",
    "Wfc_FRACT_valid_fraction", "bubble_valid_fraction",
    "bulk_density_valid_fraction", "expt_valid_fraction",
    "phi_s_valid_fraction", "porosity_valid_fraction",
    "quartz_valid_fraction", "resid_moist_valid_fraction",
)
PROVENANCE_2D = (
    "soil_depth_source_class", "soil_depth_nearest_distance_km",
    "baseflow_source_distance_km",
)


def _indices(global_values: np.ndarray, tile_values: np.ndarray) -> np.ndarray:
    lookup = {round(float(value), 8): index for index, value in enumerate(global_values)}
    try:
        return np.asarray([lookup[round(float(value), 8)] for value in tile_values])
    except KeyError as error:
        raise ValueError(f"Tile coordinate is absent from the template grid: {error}") from error


def assemble_global_image_candidate(
    tile_directory: Path,
    template_file: Path,
    domain_file: Path,
    output_file: Path,
) -> None:
    """Copy a complete template and replace only canonical soil fields."""
    paths = sorted(tile_directory.glob("*.nc"))
    if len(paths) != 303:
        raise ValueError(f"Expected 303 canonical tiles, found {len(paths)}")
    if output_file.exists():
        raise FileExistsError(f"Refusing to overwrite {output_file}")
    output_file.parent.mkdir(parents=True, exist_ok=True)
    temporary = output_file.with_suffix(output_file.suffix + ".partial")
    if temporary.exists():
        raise FileExistsError(f"Stale atomic output exists: {temporary}")

    with xr.open_dataset(template_file, decode_cf=False) as template:
        global_lat = np.asarray(template.lat.values)
        global_lon = np.asarray(template.lon.values)
    with xr.open_dataset(domain_file) as domain:
        mask = np.asarray(domain["mask"].values > 0)
        if not np.allclose(domain.lat, global_lat) or not np.allclose(domain.lon, global_lon):
            raise ValueError("Template and canonical domain grids differ")

    shape3 = (3, global_lat.size, global_lon.size)
    shape2 = (global_lat.size, global_lon.size)
    fields = {name: np.full(shape3, np.nan, dtype=np.float32) for name in DIRECT_3D}
    fields["depth"] = np.full(shape3, np.nan, dtype=np.float32)
    porosity = np.full(shape3, np.nan, dtype=np.float32)
    fields.update({name: np.full(shape2, np.nan, dtype=np.float32) for name in DIRECT_2D})
    provenance = {
        name: np.zeros(shape3, dtype=np.uint8) if name.endswith("flag")
        else np.full(shape3, np.nan, dtype=np.float32)
        for name in PROVENANCE_3D
    }
    provenance.update({
        name: np.zeros(shape2, dtype=np.int8) if name.endswith("class")
        else np.full(shape2, np.nan, dtype=np.float32)
        for name in PROVENANCE_2D
    })
    provenance_attrs: dict[str, dict[str, object]] = {}
    repair_count = 0
    moisture_default_count = 0
    phi_compatibility_count = 0
    wilting_repair_count = 0
    critical_repair_count = 0
    coverage = np.zeros(shape2, dtype=np.uint16)

    reference_attrs: dict[str, str] | None = None
    for path in paths:
        with xr.open_dataset(path) as tile:
            iy = _indices(global_lat, tile.lat.values)
            ix = _indices(global_lon, tile.lon.values)
            target = np.ix_(np.arange(3), iy, ix)
            tile_active2 = np.asarray(tile["active_mask"].values, dtype=bool)
            tile_active3 = np.broadcast_to(tile_active2, (3,) + tile_active2.shape)
            coverage_target = np.ix_(iy, ix)
            coverage[coverage_target] += tile_active2.astype(np.uint16)
            for name in DIRECT_3D:
                current = fields[name][target]
                current[tile_active3] = np.asarray(tile[name].values, dtype=np.float32)[tile_active3]
                fields[name][target] = current
            current = fields["depth"][target]
            current[tile_active3] = np.asarray(tile["soil_depth"].values, dtype=np.float32)[tile_active3]
            fields["depth"][target] = current
            current = porosity[target]
            current[tile_active3] = np.asarray(tile["porosity"].values, dtype=np.float32)[tile_active3]
            porosity[target] = current
            target2 = np.ix_(iy, ix)
            for name in DIRECT_2D:
                current = fields[name][target2]
                current[tile_active2] = np.asarray(tile[name].values, dtype=np.float32)[tile_active2]
                fields[name][target2] = current
            for name in PROVENANCE_3D:
                current = provenance[name][target]
                current[tile_active3] = np.asarray(tile[name].values, dtype=provenance[name].dtype)[tile_active3]
                provenance[name][target] = current
                provenance_attrs.setdefault(name, dict(tile[name].attrs))
            for name in PROVENANCE_2D:
                current = provenance[name][target2]
                current[tile_active2] = np.asarray(tile[name].values, dtype=provenance[name].dtype)[tile_active2]
                provenance[name][target2] = current
                provenance_attrs.setdefault(name, dict(tile[name].attrs))
            repair_count += int(tile.attrs.get("isolated_bulk_density_gapfill_count", 0))
            moisture_default_count += int(tile.attrs.get("vic_moisture_invalid_default_count", 0))
            phi_compatibility_count += int(tile.attrs.get("phi_s_historical_unused_zero_count", 0))
            wilting_repair_count += int(
                tile.attrs.get("vic_wilting_raised_above_residual_count", 0)
            )
            critical_repair_count += int(tile.attrs.get("vic_critical_moisture_raised_above_wilting_count", 0))
            if reference_attrs is None:
                reference_attrs = dict(tile.attrs)

    if reference_attrs is None:
        raise ValueError("No input tile metadata found")
    if np.any(coverage[mask] != 1) or np.any(coverage[~mask] != 0):
        unique, counts = np.unique(coverage, return_counts=True)
        raise ValueError(f"Tile active coverage does not partition the domain: {dict(zip(unique, counts))}")
    for name, values in fields.items():
        active = np.broadcast_to(mask, values.shape) if values.ndim == 3 else mask
        if np.count_nonzero(~np.isfinite(values[active])):
            raise ValueError(f"{name} has missing values on the canonical active mask")

    bulk_density = fields["bulk_density"]
    fields["soil_density"] = bulk_density / (1.0 - porosity)
    fields["max_moist"] = porosity * fields["depth"] * 1000.0
    fields["init_moist"] = fields["Wcr_FRACT"] * fields["max_moist"]

    shutil.copy2(template_file, temporary)
    try:
        with Dataset(temporary, "r+") as output:
            output.variables["run_cell"][:] = mask.astype(np.int32)
            for name, values in fields.items():
                variable = output.variables[name]
                fill = getattr(variable, "_FillValue", np.nan)
                encoded = np.where(mask[None, :, :] if values.ndim == 3 else mask, values, fill)
                variable[:] = encoded
                variable.setncattr("soil_replacement_source", str(tile_directory.resolve()))
            for name, values in provenance.items():
                dimensions = ("nlayer", "lat", "lon") if values.ndim == 3 else ("lat", "lon")
                fill = 0 if np.issubdtype(values.dtype, np.integer) else np.nan
                variable = output.createVariable(
                    name, values.dtype, dimensions, fill_value=fill,
                    zlib=True, complevel=4, shuffle=True,
                    chunksizes=(1, 420, 1080) if values.ndim == 3 else (420, 1080),
                )
                variable[:] = values
                for attribute, value in provenance_attrs[name].items():
                    if attribute != "_FillValue":
                        variable.setncattr(attribute, value)
            output.variables["depth"].setncattr("units", "m")
            output.variables["init_moist"].setncattr("units", "mm")
            output.variables["max_moist"].setncattr("units", "mm")
            output.setncattr("product_stage", "image_driver_smoke_candidate")
            output.setncattr("not_authorized_for_global_production", "true")
            output.setncattr("soil_route", "SoilGrids2 continuous Cosby with Nijssen effective depth")
            output.setncattr("soil_tile_source", str(tile_directory.resolve()))
            output.setncattr("non_soil_template", str(template_file.resolve()))
            output.setncattr("canonical_domain", str(domain_file.resolve()))
            output.setncattr("vic_driver", "image")
            output.setncattr("vic_baseflow_option", reference_attrs["vic_baseflow_option"])
            output.setncattr("baseflow_parameter_semantics", reference_attrs["baseflow_parameter_semantics"])
            output.setncattr("baseflow_runtime_used_when_GWM_true", reference_attrs.get(
                "baseflow_runtime_used_when_GWM_true", "false"
            ))
            output.setncattr("soil_depth_observation_based", reference_attrs["soil_depth_observation_based"])
            output.setncattr("isolated_bulk_density_gapfill_count", repair_count)
            output.setncattr("vic_moisture_invalid_default_count", moisture_default_count)
            output.setncattr("phi_s_historical_unused_zero_count", phi_compatibility_count)
            output.setncattr("vic_wilting_raised_above_residual_count", wilting_repair_count)
            output.setncattr("vic_critical_moisture_raised_above_wilting_count", critical_repair_count)
            output.setncattr("vic_critical_moisture_definition", reference_attrs["vic_critical_moisture_definition"])
        temporary.replace(output_file)
    except Exception:
        if temporary.exists():
            temporary.unlink()
        raise
