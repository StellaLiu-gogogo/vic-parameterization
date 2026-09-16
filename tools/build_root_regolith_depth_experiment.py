#!/usr/bin/env python3
"""Build a global 5-minute root--regolith depth sensitivity candidate."""

from __future__ import annotations

from argparse import ArgumentParser
import hashlib
import json
from pathlib import Path
import shutil

from netCDF4 import Dataset
import numpy as np
import rasterio
from rasterio.transform import from_bounds
from rasterio.warp import Resampling, reproject
from scipy.ndimage import distance_transform_edt

from vic_parameter.soil.effective_depth_experiment import combine_root_regolith_depth


FILL = np.float32(-9999.0)


def checksum(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def target_transform(lat: np.ndarray, lon: np.ndarray):
    dy = float(np.median(np.diff(lat)))
    dx = float(np.median(np.diff(lon)))
    return from_bounds(
        float(lon[0] - dx / 2), float(lat[0] - dy / 2),
        float(lon[-1] + dx / 2), float(lat[-1] + dy / 2),
        lon.size, lat.size,
    )


def regrid_raster(
    path: Path,
    lat: np.ndarray,
    lon: np.ndarray,
    *,
    extra_nodata: float | None = None,
) -> np.ndarray:
    destination = np.full((lat.size, lon.size), np.nan, dtype=np.float32)
    with rasterio.open(path) as source:
        values = source.read(1).astype(np.float32)
        if source.nodata is not None:
            values[values == source.nodata] = np.nan
        if extra_nodata is not None:
            values[values == extra_nodata] = np.nan
        reproject(
            source=values, destination=destination,
            src_transform=source.transform, src_crs=source.crs,
            src_nodata=np.nan, dst_transform=target_transform(lat, lon),
            dst_crs="EPSG:4326", dst_nodata=np.nan, resampling=Resampling.average,
        )
    return np.flipud(destination)


def regrid_netcdf(path: Path, variable: str, lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
    with Dataset(path) as source:
        source.set_auto_mask(False)
        src_lat = np.asarray(source.variables["lat"][:], dtype=np.float64)
        src_lon = np.asarray(source.variables["lon"][:], dtype=np.float64)
        field = source.variables[variable]
        values = np.asarray(field[:], dtype=np.float32)
        nodata = float(getattr(field, "_FillValue", -9999.0))
    src_dx = float(np.median(np.diff(src_lon)))
    src_dy = float(np.median(np.diff(src_lat)))
    source_transform = from_bounds(
        float(src_lon[0] - src_dx / 2), float(src_lat[0] - src_dy / 2),
        float(src_lon[-1] + src_dx / 2), float(src_lat[-1] + src_dy / 2),
        src_lon.size, src_lat.size,
    )
    destination = np.full((lat.size, lon.size), np.nan, dtype=np.float32)
    reproject(
        source=np.flipud(values), destination=destination,
        src_transform=source_transform, src_crs="EPSG:4326", src_nodata=nodata,
        dst_transform=target_transform(lat, lon), dst_crs="EPSG:4326",
        dst_nodata=np.nan, resampling=Resampling.average,
    )
    return np.flipud(destination)


def stats(values: np.ndarray, active: np.ndarray) -> dict[str, float | int]:
    selected = np.asarray(values, dtype=np.float64)[active & np.isfinite(values)]
    return {
        "count": int(selected.size), "minimum": float(selected.min()),
        "q05": float(np.quantile(selected, 0.05)),
        "median": float(np.median(selected)), "mean": float(selected.mean()),
        "q95": float(np.quantile(selected, 0.95)), "maximum": float(selected.max()),
    }


def fill_material_gaps(
    material: np.ndarray,
    active: np.ndarray,
    resolution_degrees: float,
    *,
    maximum_nearest_degrees: float = 0.5,
    nonrestricting_fallback_m: float = 3.0,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Fill small coastal gaps locally and flag unsupported remote cells.

    Flags: 0=native/aggregated value, 1=nearest value within the bound,
    2=no bounded donor; use a non-restricting model-maximum fallback.
    """
    result = np.asarray(material, dtype=np.float64).copy()
    missing = active & ~np.isfinite(result)
    distance_cells, indices = distance_transform_edt(
        ~np.isfinite(result), return_indices=True
    )
    distance_degrees = distance_cells * resolution_degrees
    local = missing & (distance_degrees <= maximum_nearest_degrees)
    remote = missing & ~local
    result[local] = result[indices[0][local], indices[1][local]]
    result[remote] = nonrestricting_fallback_m
    flag = np.zeros(result.shape, dtype=np.uint8)
    flag[local] = 1
    flag[remote] = 2
    return result, flag, distance_degrees.astype(np.float32)


def write_diagnostic(
    path: Path, lat: np.ndarray, lon: np.ndarray, mask: np.ndarray,
    fields: dict[str, np.ndarray], attributes: dict[str, str | float | int],
) -> None:
    temporary = path.with_suffix(path.suffix + ".partial")
    if path.exists() or temporary.exists():
        raise FileExistsError(f"Refusing to overwrite {path} or {temporary}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with Dataset(temporary, "w", format="NETCDF4") as output:
        output.createDimension("lat", lat.size); output.createDimension("lon", lon.size)
        output.createVariable("lat", "f8", ("lat",))[:] = lat
        output.createVariable("lon", "f8", ("lon",))[:] = lon
        output.createVariable("run_cell", "u1", ("lat", "lon"), zlib=True)[:] = mask
        for name, values in fields.items():
            dtype = "u1" if values.dtype == np.uint8 else "f4"
            kwargs = {"zlib": True, "shuffle": True, "chunksizes": (120, 240)}
            if dtype == "f4": kwargs["fill_value"] = FILL
            variable = output.createVariable(name, dtype, ("lat", "lon"), **kwargs)
            if dtype == "f4": variable[:] = np.where(mask & np.isfinite(values), values, FILL)
                
            else:
                variable[:] = np.where(mask, values, 0)
        for name, value in attributes.items(): output.setncattr(name, value)
    temporary.replace(path)


def main() -> None:
    parser = ArgumentParser()
    parser.add_argument("source_candidate", type=Path)
    parser.add_argument("domain", type=Path)
    parser.add_argument("pelletier", type=Path)
    parser.add_argument("root_storage", type=Path)
    parser.add_argument("root_depth", type=Path)
    parser.add_argument("wtd", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("diagnostic", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    for path in (args.candidate, args.diagnostic, args.report):
        if path.exists(): raise FileExistsError(f"Refusing to overwrite {path}")

    with Dataset(args.domain) as domain:
        domain.set_auto_mask(False)
        lat = np.asarray(domain.variables["lat"][:], dtype=np.float64)
        lon = np.asarray(domain.variables["lon"][:], dtype=np.float64)
        mask = np.asarray(domain.variables["mask"][:] > 0)
    # This historical GeoTIFF declares nodata=-1 while GDAL/R expose the
    # underlying unsigned byte as 255. The legacy producer likewise used
    # NAvalue=255. Treat both encodings as nodata and reject range leakage.
    material = regrid_raster(args.pelletier, lat, lon, extra_nodata=255.0)
    finite_material = material[np.isfinite(material)]
    if finite_material.size == 0 or finite_material.min() < 0 or finite_material.max() > 50:
        raise ValueError(
            f"Pelletier range after nodata decoding is {finite_material.min()}..{finite_material.max()} m"
        )
    resolution = float(np.median(np.diff(lat)))
    material, material_source_flag, material_nearest_distance = fill_material_gaps(
        material, mask, resolution
    )
    root_storage = regrid_netcdf(args.root_storage, "cwdx80_forcing", lat, lon)
    root_depth = regrid_netcdf(args.root_depth, "zroot_cwdx80_forcing", lat, lon) / 1000.0
    wtd = regrid_raster(args.wtd, lat, lon)
    result = combine_root_regolith_depth(material, root_depth)

    with Dataset(args.source_candidate) as source:
        source.set_auto_mask(False)
        nauta_layer2 = np.asarray(source.variables["depth"][1], dtype=np.float64)
    delta = result.layer2_depth_m - nauta_layer2
    strict = mask & result.root_depth_available & np.isfinite(result.layer2_depth_m)
    valid = mask & np.isfinite(result.layer2_depth_m)
    missing_active = mask & ~valid
    if np.any(missing_active):
        raise ValueError(f"Experiment is missing {np.count_nonzero(missing_active)} active cells")

    fields = {
        "pelletier_material_depth_m": material,
        "stocker_root_storage_mm": root_storage,
        "stocker_apparent_root_depth_m": root_depth,
        "wtd_ensemble_m_diagnostic_only": wtd,
        "upper_profile_depth_m": result.upper_profile_depth_m,
        "layer2_depth_experiment_m": result.layer2_depth_m,
        "layer2_depth_nauta_m": nauta_layer2,
        "layer2_depth_delta_m": delta,
        "limiting_source": result.limiting_source,
        "root_depth_available": result.root_depth_available.astype(np.uint8),
        "shallow_material_overridden": result.shallow_material_overridden.astype(np.uint8),
        "pelletier_source_flag": material_source_flag,
        "pelletier_nearest_distance_degrees": material_nearest_distance,
    }
    attrs = {
        "product_id": "root_regolith_depth_sensitivity_5m_candidate_v2",
        "status": "diagnostic_sensitivity_not_production",
        "formula": "upper=max(0.6,min(Pelletier_material,Stocker_root_if_available,3.0)); layer2=upper-0.3",
        "root_missing_fallback": "max(0.6,min(Pelletier_material,3.0))",
        "wtd_role": "diagnostic_only_not_used_in_static_vic_depth",
        "limiting_source_codes": "0:missing;1:Stocker_root;2:Pelletier_material;3:model_maximum;4:minimum_profile_override",
        "pelletier_source_flag_codes": "0:native_or_aggregated;1:nearest_within_0.5_degree;2:nonrestricting_3m_fallback",
    }
    write_diagnostic(args.diagnostic, lat, lon, mask, fields, attrs)

    temporary = args.candidate.with_suffix(args.candidate.suffix + ".partial")
    args.candidate.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(args.source_candidate, temporary)
    try:
        with Dataset(temporary, "r+") as output:
            output.set_auto_mask(False)
            depth = output.variables["depth"]
            max_moist = output.variables["max_moist"]
            init_moist = output.variables["init_moist"]
            wfc = output.variables["Wfc_FRACT"]
            old_max = np.asarray(max_moist[1], dtype=np.float64)
            porosity = old_max / (nauta_layer2 * 1000.0)
            new_max = porosity * result.layer2_depth_m * 1000.0
            new_init = np.asarray(wfc[1], dtype=np.float64) * new_max
            depth[1] = np.where(mask, result.layer2_depth_m, nauta_layer2)
            max_moist[1] = np.where(mask, new_max, old_max)
            old_init = np.asarray(init_moist[1], dtype=np.float64)
            init_moist[1] = np.where(mask, new_init, old_init)
            output.setncattr("product_id", "nauta_mpr_root_regolith_depth_sensitivity_5m_candidate_v2")
            output.setncattr("depth_sensitivity_formula", attrs["formula"])
            output.setncattr("depth_sensitivity_diagnostic", str(args.diagnostic.resolve()))
            output.setncattr("not_authorized_for_global_production", "true")
        temporary.replace(args.candidate)
    except Exception:
        if temporary.exists(): temporary.unlink()
        raise

    active_count = int(mask.sum())
    payload = {
        "schema_version": 1, "ok": True, "active_cell_count": active_count,
        "inputs": {name: {"path": str(path.resolve()), "sha256": checksum(path)} for name, path in {
            "source_candidate": args.source_candidate, "domain": args.domain,
            "pelletier": args.pelletier, "root_storage": args.root_storage,
            "root_depth": args.root_depth, "wtd": args.wtd}.items()},
        "outputs": {"candidate": str(args.candidate.resolve()), "diagnostic": str(args.diagnostic.resolve())},
        "statistics": {name: stats(values, mask) for name, values in fields.items() if values.dtype != np.uint8},
        "strict_root_coverage_count": int(strict.sum()),
        "strict_root_coverage_fraction": float(strict.sum() / active_count),
        "limiting_source_counts": {str(code): int(np.count_nonzero(mask & (result.limiting_source == code))) for code in range(5)},
        "shallow_material_override_count": int(np.count_nonzero(mask & result.shallow_material_overridden)),
        "pelletier_source_flag_counts": {str(code): int(np.count_nonzero(mask & (material_source_flag == code))) for code in range(3)},
        "pelletier_maximum_nearest_distance_degrees": 0.5,
        "nauta_layer2_ge_4p999_fraction": float(np.mean(nauta_layer2[mask] >= 4.999)),
        "experiment_layer2_ge_2p699_fraction": float(np.mean(result.layer2_depth_m[mask] >= 2.699)),
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    partial = args.report.with_suffix(args.report.suffix + ".partial")
    partial.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    partial.replace(args.report)


if __name__ == "__main__":
    main()
