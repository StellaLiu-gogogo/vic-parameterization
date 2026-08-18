#!/usr/bin/env python3
"""Convert one annual Cv16 interface into VIC-WUR YEAR land-use forcing."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path

import netCDF4
import numpy as np


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(8 * 1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--year", type=int, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--y-chunk", type=int, default=120)
    args = parser.parse_args()
    if args.output.exists() or args.manifest.exists():
        raise FileExistsError("refusing to overwrite land-use forcing product")
    partial = args.output.with_suffix(args.output.suffix + ".partial")
    if partial.exists():
        raise FileExistsError(f"stale partial exists: {partial}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    maximum_error = 0.0
    valid_cells = 0
    try:
        with netCDF4.Dataset(args.source) as source, netCDF4.Dataset(partial, "w", format="NETCDF4") as target:
            classes = np.asarray(source["veg_class"][:])
            if not np.array_equal(classes, np.arange(1, 17)):
                raise ValueError("expected Version-A classes 1..16")
            nlat, nlon = len(source.dimensions["lat"]), len(source.dimensions["lon"])
            target.createDimension("time", 1)
            target.createDimension("veg_class", 16)
            target.createDimension("lat", nlat)
            target.createDimension("lon", nlon)
            time = target.createVariable("time", "f8", ("time",))
            time[:] = [0.0]
            time.units = f"days since {args.year}-01-01 00:00:00"
            time.calendar = "standard"
            for name in ("veg_class", "lat", "lon"):
                src = source[name]
                dst = target.createVariable(name, src.dtype, src.dimensions)
                dst[:] = src[:]
                dst.setncatts({key: src.getncattr(key) for key in src.ncattrs() if key != "_FillValue"})
            coverage = target.createVariable(
                "coverage", "f4", ("time", "veg_class", "lat", "lon"),
                fill_value=np.nan, zlib=True, complevel=4, shuffle=True,
                fletcher32=True, chunksizes=(1, 1, min(args.y_chunk, nlat), min(480, nlon)),
            )
            coverage.units = "1"
            coverage.long_name = "annual vegetation coverage fraction"
            for start in range(0, nlat, args.y_chunk):
                stop = min(start + args.y_chunk, nlat)
                block = np.ma.filled(source["Cv"][:, start:stop, :], np.nan).astype("f4")
                valid = np.ma.filled(source["Nveg"][start:stop, :], -1) >= 0
                closure = np.nansum(block, axis=0)
                if valid.any():
                    maximum_error = max(maximum_error, float(np.max(np.abs(closure[valid] - 1.0))))
                    valid_cells += int(valid.sum())
                if np.any(np.nan_to_num(block, nan=0.0) < 0):
                    raise ValueError("negative Cv encountered")
                block[:, ~valid] = np.nan
                coverage[0, :, start:stop, :] = block
            target.product_status = "Version-A annual dynamic land-use forcing"
            target.forcing_contract = "PLUGIN_FORCE_TYPE CV coverage YEAR <prefix>"
            target.source_cv16 = str(args.source.resolve())
            target.year = args.year
        os.replace(partial, args.output)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise
    if maximum_error > 2e-6:
        raise RuntimeError(f"Cv closure error {maximum_error} exceeds tolerance")
    payload = {
        "schema_version": 1,
        "status": "pass",
        "year": args.year,
        "valid_cells": valid_cells,
        "maximum_cv_closure_error": maximum_error,
        "output": str(args.output.resolve()),
        "sha256": sha256(args.output),
    }
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    args.manifest.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
