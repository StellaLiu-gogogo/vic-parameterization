#!/usr/bin/env python3
"""Build VIC snow-band parameters from an aligned high-resolution DEM."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path

import numpy as np
import rasterio
from netCDF4 import Dataset
from rasterio.windows import Window

from vic_parameter.snowbands import (
    aggregate_cell,
    required_band_count,
    validate_active_cell,
)


FILL_FLOAT = -9999.0
FILL_INT = -1


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dem", type=Path, required=True)
    parser.add_argument("--domain", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--band-width-m", type=float, required=True)
    parser.add_argument("--max-bands", type=int, required=True)
    parser.add_argument("--compression-level", type=int, default=4)
    return parser.parse_args()


def _mask_variable(domain: Dataset):
    for name in ("mask", "run_cell"):
        if name in domain.variables:
            return domain[name]
    raise ValueError("domain must contain mask or run_cell")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> None:
    args = parse_args()
    for target in (args.output, args.report):
        if target.exists():
            raise FileExistsError(f"refusing to overwrite {target}")
    partial_output = args.output.with_suffix(args.output.suffix + ".partial")
    if partial_output.exists():
        raise FileExistsError(
            f"stale partial output exists; inspect it before retrying: {partial_output}"
        )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    dem_sha256 = _sha256(args.dem)

    with Dataset(args.domain) as domain, rasterio.open(args.dem) as dem:
        lat = np.asarray(domain["lat"][:], dtype=np.float64)
        lon = np.asarray(domain["lon"][:], dtype=np.float64)
        mask_var = _mask_variable(domain)
        if mask_var.dimensions != ("lat", "lon"):
            raise ValueError(f"unexpected mask dimensions: {mask_var.dimensions}")
        if lat.size < 1 or lon.size < 1:
            raise ValueError("empty target grid")
        if not np.all(np.diff(lat) > 0) or not np.all(np.diff(lon) > 0):
            raise ValueError("target lat/lon must be strictly ascending")

        target_res_x = float(np.median(np.diff(lon)))
        target_res_y = float(np.median(np.diff(lat)))
        factor_x = target_res_x / abs(dem.transform.a)
        factor_y = target_res_y / abs(dem.transform.e)
        fx, fy = int(round(factor_x)), int(round(factor_y))
        if not np.isclose(factor_x, fx) or not np.isclose(factor_y, fy):
            raise ValueError("DEM resolution is not an integer subdivision")
        if dem.width != lon.size * fx or dem.height != lat.size * fy:
            raise ValueError(
                "DEM shape is not aligned with the complete target grid: "
                f"DEM={dem.height}x{dem.width}, target={lat.size}x{lon.size}, "
                f"factor={fy}x{fx}"
            )
        expected_left = lon[0] - target_res_x / 2
        expected_top = lat[-1] + target_res_y / 2
        if not np.isclose(dem.bounds.left, expected_left, atol=1e-8):
            raise ValueError("DEM and target longitude bounds are not aligned")
        if not np.isclose(dem.bounds.top, expected_top, atol=1e-8):
            raise ValueError("DEM and target latitude bounds are not aligned")

        # NetCDF dimensions are globally fixed. First determine the largest
        # Nelev among active cells, then omit globally empty trailing bands.
        observed_max_bands = 0
        missing_active = 0
        active_cells_with_partial_dem = 0
        valid_dem_pixel_hist = np.zeros(fx * fy + 1, dtype=np.int64)
        preflight_hist = np.zeros(args.max_bands + 1, dtype=np.int64)
        for lat_index in range(lat.size):
            source_row = (lat.size - 1 - lat_index) * fy
            fine = dem.read(
                1,
                window=Window(0, source_row, dem.width, fy),
                masked=True,
            )
            fine = np.ma.asarray(fine).reshape(fy, lon.size, fx)
            mask_row = np.ma.filled(mask_var[lat_index, :], 0).astype(bool)
            for lon_index in np.flatnonzero(mask_row):
                values = np.ma.asarray(fine[:, lon_index, :]).compressed()
                if values.size == 0:
                    missing_active += 1
                    continue
                valid_dem_pixel_hist[values.size] += 1
                if values.size < fx * fy:
                    active_cells_with_partial_dem += 1
                required = required_band_count(
                    values, band_width_m=args.band_width_m
                )
                if required > args.max_bands:
                    raise ValueError(
                        f"active cell lat_index={lat_index}, "
                        f"lon_index={lon_index} requires {required} bands; "
                        f"configured ceiling is {args.max_bands}"
                    )
                observed_max_bands = max(observed_max_bands, required)
                preflight_hist[required] += 1
        if missing_active:
            raise RuntimeError(
                f"{missing_active} active cells have no valid DEM data"
            )
        if observed_max_bands < 1:
            raise RuntimeError("domain contains no active cells with valid DEM")

        with Dataset(partial_output, "w", format="NETCDF4") as out:
            out.createDimension("snow_band", observed_max_bands)
            out.createDimension("lat", lat.size)
            out.createDimension("lon", lon.size)
            out.createVariable("snow_band", "i4", ("snow_band",))[:] = np.arange(
                1, observed_max_bands + 1
            )
            out.createVariable("lat", "f8", ("lat",))[:] = lat
            out.createVariable("lon", "f8", ("lon",))[:] = lon
            out["lat"].units = "degrees_north"
            out["lon"].units = "degrees_east"
            out["snow_band"].units = "band"

            compression = dict(
                zlib=True,
                complevel=args.compression_level,
                shuffle=True,
                fletcher32=True,
            )
            nelev_var = out.createVariable(
                "Nelev", "i2", ("lat", "lon"), fill_value=FILL_INT, **compression
            )
            elev_var = out.createVariable(
                "elev", "f8", ("lat", "lon"), fill_value=FILL_FLOAT, **compression
            )
            band_elev_var = out.createVariable(
                "elevation",
                "f8",
                ("snow_band", "lat", "lon"),
                fill_value=FILL_FLOAT,
                chunksizes=(1, 60, min(720, lon.size)),
                **compression,
            )
            area_var = out.createVariable(
                "AreaFract",
                "f8",
                ("snow_band", "lat", "lon"),
                fill_value=FILL_FLOAT,
                chunksizes=(1, 60, min(720, lon.size)),
                **compression,
            )
            precip_var = out.createVariable(
                "Pfactor",
                "f8",
                ("snow_band", "lat", "lon"),
                fill_value=FILL_FLOAT,
                chunksizes=(1, 60, min(720, lon.size)),
                **compression,
            )
            nelev_var.units, nelev_var.long_name = "index", "Number of active snow bands"
            elev_var.units, elev_var.long_name = "m", "Mean grid-cell elevation"
            band_elev_var.units, band_elev_var.long_name = "m", "Snow-band elevation"
            area_var.units, area_var.long_name = (
                "fraction",
                "Fraction of grid-cell area in each snow band",
            )
            precip_var.units, precip_var.long_name = (
                "fraction",
                "Fraction of cell precipitation assigned to each snow band",
            )
            out.source_dem = str(args.dem.resolve())
            out.source_domain = str(args.domain.resolve())
            out.band_definition = (
                "minimum-elevation-anchored, right-closed intervals"
            )
            out.band_width_m = args.band_width_m
            out.configured_max_bands = args.max_bands
            out.observed_max_bands = observed_max_bands
            out.source_dem_sha256 = dem_sha256
            out.elev_definition = (
                "arithmetic mean of valid fine-resolution DEM pixels"
            )
            out.inactive_cell_policy = "_FillValue for all data variables"
            out.inactive_band_policy = (
                "AreaFract=Pfactor=0 and elevation=elev, giving Tfactor=0"
            )
            out.note = (
                "Pfactor stores precipitation fractions. VIC converts these "
                "to band multipliers by dividing by AreaFract."
            )

            active_count = 0
            nelev_hist = np.zeros(observed_max_bands + 1, dtype=np.int64)
            for lat_index in range(lat.size):
                source_row = (lat.size - 1 - lat_index) * fy
                fine = dem.read(
                    1,
                    window=Window(0, source_row, dem.width, fy),
                    masked=True,
                )
                fine = np.ma.asarray(fine).reshape(fy, lon.size, fx)
                mask_row = np.ma.filled(mask_var[lat_index, :], 0).astype(bool)

                nelev = np.full(lon.size, FILL_INT, dtype=np.int16)
                mean_elev = np.full(lon.size, FILL_FLOAT, dtype=np.float64)
                band_elev = np.full(
                    (observed_max_bands, lon.size), FILL_FLOAT, dtype=np.float64
                )
                area = np.full_like(band_elev, FILL_FLOAT)
                precip = np.full_like(band_elev, FILL_FLOAT)

                for lon_index in np.flatnonzero(mask_row):
                    values = np.ma.asarray(fine[:, lon_index, :]).compressed()
                    if values.size == 0:
                        missing_active += 1
                        continue
                    result = aggregate_cell(
                        values,
                        band_width_m=args.band_width_m,
                        max_bands=observed_max_bands,
                    )
                    validate_active_cell(result)
                    nelev[lon_index] = result.active_bands
                    mean_elev[lon_index] = result.mean_elevation
                    band_elev[:, lon_index] = result.elevation
                    area[:, lon_index] = result.area_fraction
                    precip[:, lon_index] = result.precipitation_fraction
                    active_count += 1
                    nelev_hist[result.active_bands] += 1

                nelev_var[lat_index, :] = nelev
                elev_var[lat_index, :] = mean_elev
                band_elev_var[:, lat_index, :] = band_elev
                area_var[:, lat_index, :] = area
                precip_var[:, lat_index, :] = precip

    os.replace(partial_output, args.output)
    report = {
        "status": "pass",
        "dem": str(args.dem.resolve()),
        "domain": str(args.domain.resolve()),
        "output": str(args.output.resolve()),
        "band_width_m": args.band_width_m,
        "configured_max_bands": args.max_bands,
        "output_snow_band_dimension": observed_max_bands,
        "dem_sha256": dem_sha256,
        "fine_pixels_per_complete_cell": int(fx * fy),
        "active_cells_with_partial_dem": active_cells_with_partial_dem,
        "valid_dem_pixel_count_histogram": {
            str(i): int(valid_dem_pixel_hist[i])
            for i in range(1, fx * fy + 1)
            if valid_dem_pixel_hist[i]
        },
        "active_cells_written": active_count,
        "active_band_histogram": {
            str(i): int(nelev_hist[i])
            for i in range(1, observed_max_bands + 1)
        },
    }
    args.report.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
