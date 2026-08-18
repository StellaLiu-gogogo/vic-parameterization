#!/usr/bin/env python3
"""Build the B3 numerical-barren patch for human-impact class 16."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import netCDF4
import numpy as np
import yaml


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--activity-mask", type=Path, required=True)
    parser.add_argument("--contract", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--row-chunk", type=int, default=120)
    args = parser.parse_args()
    if args.output.exists() or args.manifest.exists():
        raise FileExistsError("refusing to overwrite B3 output")
    contract = yaml.safe_load(args.contract.read_text())
    if contract["class_id"] != 16:
        raise ValueError("numerical barren must be human-impact class 16")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    partial = args.output.with_suffix(args.output.suffix + ".partial")
    try:
        with netCDF4.Dataset(args.activity_mask) as source, netCDF4.Dataset(partial, "w", format="NETCDF4") as target:
            nlat, nlon = len(source.dimensions["lat"]), len(source.dimensions["lon"])
            target.createDimension("time", 240)
            target.createDimension("month", 12)
            target.createDimension("root_zone", 3)
            target.createDimension("lat", nlat)
            target.createDimension("lon", nlon)
            for name in ("lat", "lon"):
                src = source[name]; dst = target.createVariable(name, src.dtype, (name,)); dst[:] = src[:]
                dst.setncatts({key: src.getncattr(key) for key in src.ncattrs() if key != "_FillValue"})
            target.createVariable("time", "i2", ("time",))[:] = np.arange(240)
            target.createVariable("month", "i1", ("month",))[:] = np.arange(1, 13)
            target.createVariable("root_zone", "i1", ("root_zone",))[:] = np.arange(1, 4)
            common = dict(zlib=True, complevel=4, shuffle=True, fletcher32=True)
            dynamic = {name: target.createVariable(name, "f4", ("time", "lat", "lon"), fill_value=np.nan, chunksizes=(1, min(args.row_chunk, nlat), min(720, nlon)), **common) for name in ("LAI", "fcanopy", "albedo")}
            static_monthly = {name: target.createVariable(name, "f4", ("month", "lat", "lon"), fill_value=np.nan, chunksizes=(1, min(args.row_chunk, nlat), min(720, nlon)), **common) for name in ("LAI_climatology", "fcanopy_climatology", "albedo_climatology", "veg_rough", "displacement")}
            roots = {name: target.createVariable(name, "f4", ("root_zone", "lat", "lon"), fill_value=np.nan, chunksizes=(3, min(args.row_chunk, nlat), min(720, nlon)), **common) for name in ("root_depth", "root_fract")}
            library = {}
            for name in ("overstory", "rarc", "rmin", "wind_h", "RGL", "rad_atten", "wind_atten", "trunk_ratio"):
                dtype = "i1" if name == "overstory" else "f4"
                library[name] = target.createVariable(name, dtype, ("lat", "lon"), fill_value=-127 if dtype == "i1" else np.nan, chunksizes=(min(args.row_chunk, nlat), min(720, nlon)), **common)

            mask_union = np.zeros((nlat, nlon), dtype=bool)
            for year in range(20):
                mask_union |= np.asarray(source["residual_numerical_barren_active"][year], dtype=bool)
            for row0 in range(0, nlat, args.row_chunk):
                row1 = min(row0 + args.row_chunk, nlat); mask = mask_union[row0:row1]
                for name, value in contract["canopy"].items():
                    key = "LAI" if name == "LAI" else name
                    block = np.where(mask, value, np.nan).astype("f4")
                    dynamic[key][:, row0:row1, :] = np.broadcast_to(block, (240, *block.shape))
                    static_monthly[f"{key}_climatology"][:, row0:row1, :] = np.broadcast_to(block, (12, *block.shape))
                for name, values in contract["root"].items():
                    block = np.full((3, *mask.shape), np.nan, dtype="f4")
                    for zone, value in enumerate(values): block[zone, mask] = value
                    roots[name][:, row0:row1, :] = block
                for name, value in contract["library"].items():
                    if name in static_monthly:
                        block = np.where(mask, value, np.nan).astype("f4")
                        static_monthly[name][:, row0:row1, :] = np.broadcast_to(block, (12, *block.shape))
                    else:
                        fill = -127 if name == "overstory" else np.nan
                        library[name][row0:row1, :] = np.where(mask, value, fill)
                target.sync()
            target.class_id = 16
            target.product_status = "B3 numerical-barren compatibility patch; not observed barren"
            target.mask_definition = "union of annual residual_numerical_barren_active in Version A v5 B0"
            target.contract = str(args.contract.resolve())
        partial.replace(args.output)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise

    payload = {
        "schema_version": 1,
        "status": "pass",
        "class_id": 16,
        "mask_union_cells": int(mask_union.sum()),
        "canopy_values": contract["canopy"],
        "root_values": contract["root"],
        "library_values": contract["library"],
        "output": {"path": str(args.output.resolve()), "sha256": sha256(args.output)},
        "activity_mask": {"path": str(args.activity_mask.resolve()), "sha256": sha256(args.activity_mask)},
        "contract": {"path": str(args.contract.resolve()), "sha256": sha256(args.contract)},
    }
    args.manifest.write_text(json.dumps(payload, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
