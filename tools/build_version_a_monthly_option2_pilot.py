#!/usr/bin/env python3
"""Build paired O1/O2 monthly land-use forcing for a bounded pilot region."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path

import netCDF4
import numpy as np

from vic_parameter.human_impact.monthly_landuse import crop_to_barren_monthly_cv


def digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def selected_indices(values: np.ndarray, minimum: float, maximum: float) -> np.ndarray:
    selected = np.flatnonzero((values >= minimum) & (values <= maximum))
    if not selected.size or not np.array_equal(selected, np.arange(selected[0], selected[-1] + 1)):
        raise ValueError("pilot bounds must select one contiguous coordinate window")
    return selected


def write_forcing(
    path: Path,
    year: int,
    lat: np.ndarray,
    lon: np.ndarray,
    coverage_values: np.ndarray,
    option: str,
    region: str,
) -> None:
    partial = path.with_suffix(path.suffix + ".partial")
    if path.exists() or partial.exists():
        raise FileExistsError(f"refusing to overwrite {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with netCDF4.Dataset(partial, "w", format="NETCDF4") as target:
            target.createDimension("time", 12)
            target.createDimension("veg_class", 16)
            target.createDimension("lat", lat.size)
            target.createDimension("lon", lon.size)
            time = target.createVariable("time", "f8", ("time",))
            days = 366 if year % 4 == 0 else 365
            time[:] = np.arange(12, dtype=np.float64) * days / 12
            time.units = f"days since {year}-01-01 00:00:00"
            time.calendar = "standard"
            month = target.createVariable("month", "i1", ("time",))
            month[:] = np.arange(1, 13)
            month.long_name = "calendar month represented by each forcing record"
            classes = target.createVariable("veg_class", "i2", ("veg_class",))
            classes[:] = np.arange(1, 17)
            target.createVariable("lat", "f8", ("lat",))[:] = lat
            target.createVariable("lon", "f8", ("lon",))[:] = lon
            coverage = target.createVariable(
                "coverage", "f4", ("time", "veg_class", "lat", "lon"),
                fill_value=np.nan, zlib=True, complevel=4, shuffle=True,
                fletcher32=True, chunksizes=(1, 1, min(120, lat.size), min(480, lon.size)),
            )
            coverage.units = "1"
            coverage.long_name = "monthly vegetation coverage fraction"
            coverage[:] = coverage_values
            target.title = f"Version A monthly land-use {option} pilot for {region}"
            target.product_status = "sensitivity pilot; not a global production forcing"
            target.forcing_contract = "PLUGIN_FORCE_TYPE CV coverage MONTH <prefix>"
            target.option = option
            target.region = region
            target.year = year
        os.replace(partial, path)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--monthly", type=Path, required=True)
    parser.add_argument("--annual-cv", type=Path, required=True)
    parser.add_argument("--year", type=int, required=True)
    parser.add_argument("--region", required=True)
    parser.add_argument("--lon-min", type=float, required=True)
    parser.add_argument("--lon-max", type=float, required=True)
    parser.add_argument("--lat-min", type=float, required=True)
    parser.add_argument("--lat-max", type=float, required=True)
    parser.add_argument("--o1-output", type=Path, required=True)
    parser.add_argument("--o2-output", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args()
    if args.manifest.exists():
        raise FileExistsError(f"refusing to overwrite {args.manifest}")
    with netCDF4.Dataset(args.monthly) as monthly, netCDF4.Dataset(args.annual_cv) as annual:
        lat = np.asarray(monthly["lat"][:], dtype=np.float64)
        lon = np.asarray(monthly["lon"][:], dtype=np.float64)
        if not np.allclose(lat, annual["lat"][:], rtol=0, atol=1e-10) or not np.allclose(lon, annual["lon"][:], rtol=0, atol=1e-10):
            raise ValueError("monthly and annual coordinates differ")
        yi = selected_indices(lat, args.lat_min, args.lat_max)
        xi = selected_indices(lon, args.lon_min, args.lon_max)
        ys, xs = slice(yi[0], yi[-1] + 1), slice(xi[0], xi[-1] + 1)
        cv = np.ma.filled(annual["Cv"][:, ys, xs], np.nan).astype(np.float64)
        rf = np.ma.filled(monthly["monthly_rf"][:, ys, xs], 0).astype(np.float64)
        irrigated = np.ma.filled(monthly["monthly_ir"][:, ys, xs], 0).astype(np.float64)
        paddy = np.ma.filled(monthly["monthly_paddy"][:, ys, xs], 0).astype(np.float64)
    active = np.all(np.isfinite(cv), axis=0)
    safe_cv = np.where(active[np.newaxis], cv, 0)
    safe_cv[15, ~active] = 1
    o2, fallow = crop_to_barren_monthly_cv(safe_cv, rf, irrigated, paddy)
    o1 = np.repeat(safe_cv[np.newaxis], 12, axis=0).astype(np.float32)
    o1[:, :, ~active] = np.nan
    o2[:, :, ~active] = np.nan
    maximum_error = max(
        float(np.max(np.abs(np.nansum(o1, axis=1)[:, active] - 1), initial=0)),
        float(np.max(np.abs(np.nansum(o2, axis=1)[:, active] - 1), initial=0)),
    )
    if maximum_error > 2e-6:
        raise RuntimeError(f"pilot Cv closure error {maximum_error}")
    write_forcing(args.o1_output, args.year, lat[yi], lon[xi], o1, "O1", args.region)
    write_forcing(args.o2_output, args.year, lat[yi], lon[xi], o2, "O2", args.region)
    area_delta = o2 - o1
    payload = {
        "schema_version": 1,
        "status": "pass",
        "region": args.region,
        "bounds": {"lon": [args.lon_min, args.lon_max], "lat": [args.lat_min, args.lat_max]},
        "shape": {"time": 12, "veg_class": 16, "lat": int(yi.size), "lon": int(xi.size)},
        "active_cells": int(active.sum()),
        "maximum_cv_closure_error": maximum_error,
        "paddy_gt_ir_records": int(np.sum(paddy[:, active] > irrigated[:, active] + 1e-5)),
        "monthly_fallow_fraction_sum": [float(value) for value in fallow[:, active].sum(axis=1)],
        "maximum_absolute_o2_minus_o1_cv": float(np.nanmax(np.abs(area_delta))),
        "o1": {"path": str(args.o1_output.resolve()), "sha256": digest(args.o1_output)},
        "o2": {"path": str(args.o2_output.resolve()), "sha256": digest(args.o2_output)},
        "forcing_config": "PLUGIN_FORCE_TYPE CV coverage MONTH <prefix>",
        "runtime_status": "not_run_parameter_bundle_and_irrigation_mapping_not_accepted",
    }
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    args.manifest.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
