#!/usr/bin/env python3
"""Build one year of Version A Option 2 monthly land-use forcing."""

from __future__ import annotations

import argparse
import calendar
import hashlib
import json
import os
from pathlib import Path

import netCDF4
import numpy as np

from vic_parameter.human_impact.monthly_landuse import (
    crop_to_barren_monthly_cv,
    snapshot_bracket,
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--year", type=int, required=True)
    parser.add_argument("--annual", type=Path, required=True)
    parser.add_argument("--snapshot-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--row-block", type=int, default=30)
    args = parser.parse_args()
    partial = args.output.with_suffix(args.output.suffix + ".partial")
    if args.output.exists() or args.manifest.exists() or partial.exists():
        raise FileExistsError("refusing to overwrite Option 2 product or partial")
    lower_year, upper_year, weight, temporal_rule = snapshot_bracket(args.year)
    pattern = "MIRCA-OS_v2_management_diagnostics_{}_5min_domain_exact.nc"
    lower_path = args.snapshot_root / pattern.format(lower_year)
    upper_path = args.snapshot_root / pattern.format(upper_year)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    counts = {"valid_cells": 0, "support_cells": 0, "fallow_positive_records": 0}
    maximum_closure_error = 0.0
    maximum_fallow = 0.0
    try:
        with (
            netCDF4.Dataset(args.annual) as annual,
            netCDF4.Dataset(lower_path) as lower,
            netCDF4.Dataset(upper_path) as upper,
            netCDF4.Dataset(partial, "w", format="NETCDF4") as target,
        ):
            nlat, nlon = len(annual.dimensions["lat"]), len(annual.dimensions["lon"])
            if not np.array_equal(annual["veg_class"][:], np.arange(1, 17)):
                raise ValueError("annual forcing must use classes 1..16")
            for source in (lower, upper):
                for coordinate in ("lat", "lon"):
                    if not np.allclose(source[coordinate][:], annual[coordinate][:], rtol=0, atol=1e-10):
                        raise ValueError(f"{coordinate} coordinate mismatch")
            for name, size in (("time", 12), ("veg_class", 16), ("lat", nlat), ("lon", nlon)):
                target.createDimension(name, size)
            time = target.createVariable("time", "f8", ("time",))
            time[:] = np.cumsum([0] + [calendar.monthrange(args.year, month)[1] for month in range(1, 12)])
            time.units = f"days since {args.year}-01-01 00:00:00"
            time.calendar = "standard"
            for name in ("veg_class", "lat", "lon"):
                src = annual[name]
                dst = target.createVariable(name, src.dtype, src.dimensions)
                dst[:] = src[:]
                dst.setncatts({attr: src.getncattr(attr) for attr in src.ncattrs() if attr != "_FillValue"})
            options = {"zlib": True, "complevel": 4, "shuffle": True}
            coverage = target.createVariable(
                "coverage", "f4", ("time", "veg_class", "lat", "lon"),
                fill_value=np.nan, chunksizes=(1, 1, min(args.row_block, nlat), nlon), **options,
            )
            coverage.units = "1"
            fallow_var = target.createVariable(
                "seasonal_fallow_fraction", "f4", ("time", "lat", "lon"),
                fill_value=np.nan, chunksizes=(1, min(args.row_block, nlat), nlon), **options,
            )
            fallow_var.units = "1"
            for start in range(0, nlat, args.row_block):
                rows = slice(start, min(start + args.row_block, nlat))
                annual_cv = np.ma.filled(annual["coverage"][0, :, rows, :], np.nan).astype(np.float64)
                valid = np.all(np.isfinite(annual_cv), axis=0)
                safe_cv = np.where(valid[np.newaxis], annual_cv, 0.0)
                safe_cv[15, ~valid] = 1.0
                monthly = {}
                for output_name, source_name in (("rf", "monthly_rf"), ("ir", "monthly_ir"), ("paddy", "monthly_paddy")):
                    low = np.asarray(lower[source_name][:, rows, :], dtype=np.float64)
                    high = np.asarray(upper[source_name][:, rows, :], dtype=np.float64)
                    monthly[output_name] = (1.0 - weight) * low + weight * high
                transformed, fallow = crop_to_barren_monthly_cv(
                    safe_cv, monthly["rf"], monthly["ir"], monthly["paddy"]
                )
                transformed[:, :, ~valid] = np.nan
                fallow[:, ~valid] = np.nan
                coverage[:, :, rows, :] = transformed
                fallow_var[:, rows, :] = fallow
                counts["valid_cells"] += int(valid.sum())
                support = np.max(monthly["rf"] + monthly["ir"], axis=0) > 0
                counts["support_cells"] += int((valid & support).sum())
                counts["fallow_positive_records"] += int(np.sum(fallow[:, valid] > 0))
                maximum_fallow = max(maximum_fallow, float(np.nanmax(fallow, initial=0)))
                error = np.abs(np.nansum(transformed, axis=1)[:, valid] - 1.0)
                maximum_closure_error = max(maximum_closure_error, float(error.max(initial=0)))
            target.product_status = "Version A Option 2 monthly Cv sensitivity candidate"
            target.forcing_contract = "PLUGIN_FORCE_TYPE CV coverage MONTH <prefix>"
            target.temporal_mapping = temporal_rule
            target.seasonal_transfer = "inactive annual crop envelope transferred to class 16"
            target.annual_cv_source = str(args.annual.resolve())
            target.lower_snapshot = str(lower_path.resolve())
            target.upper_snapshot = str(upper_path.resolve())
            target.year = args.year
        os.replace(partial, args.output)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise
    if maximum_closure_error > 2e-6:
        raise RuntimeError(f"monthly Cv closure error {maximum_closure_error}")
    payload = {
        "schema_version": 1, "status": "pilot_built_pending_bounded_vic_smoke",
        "year": args.year, "temporal_mapping": temporal_rule, "counts": counts,
        "maximum_cv_closure_error": maximum_closure_error,
        "maximum_seasonal_fallow_fraction": maximum_fallow,
        "output": {"path": str(args.output.resolve()), "sha256": sha256(args.output)},
    }
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    args.manifest.write_text(json.dumps(payload, indent=2) + "\n")
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
