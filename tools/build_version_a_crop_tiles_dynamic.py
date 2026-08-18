#!/usr/bin/env python3
"""Copy the accepted A1 parent canopy to three Version-A crop tiles."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
from uuid import uuid4

import netCDF4
import numpy as np

PRODUCTS = ("lai", "fcanopy", "albedo")
CLASS_IDS = np.array([12, 14, 15], dtype="int16")
CLASS_NAMES = "rainfed_crop|irrigated_non_paddy_crop|irrigated_paddy_crop"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(8 * 1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--parent", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists() or args.manifest.exists():
        raise FileExistsError("refusing to overwrite A2 output")
    token = uuid4().hex
    temporary = args.output.with_name(f".{args.output.name}.{token}.tmp.nc")
    try:
        with netCDF4.Dataset(args.parent) as source:
            lat = np.asarray(source["lat"][:]); lon = np.asarray(source["lon"][:])
            args.output.parent.mkdir(parents=True, exist_ok=True)
            with netCDF4.Dataset(temporary, "w", format="NETCDF4") as target:
                target.createDimension("time", 240); target.createDimension("crop_tile", 3)
                target.createDimension("lat", len(lat)); target.createDimension("lon", len(lon))
                for name in ("time", "lat", "lon"):
                    original = source[name]
                    copied = target.createVariable(name, original.dtype, original.dimensions)
                    copied[:] = original[:]
                    for attr in original.ncattrs():
                        if attr != "_FillValue": copied.setncattr(attr, original.getncattr(attr))
                crop_tile = target.createVariable("crop_tile", "i2", ("crop_tile",))
                crop_tile[:] = CLASS_IDS; crop_tile.class_names = CLASS_NAMES
                # Keep all three identical management tiles in one chunk so zlib
                # can encode their repetition instead of storing it three times.
                kwargs = dict(zlib=True, complevel=4, shuffle=True, fletcher32=True, chunksizes=(1, 3, 120, 240))
                fields = {}; flags = {}
                for product in PRODUCTS:
                    fields[product] = target.createVariable(product, "f4", ("time", "crop_tile", "lat", "lon"), fill_value=np.nan, **kwargs)
                    fields[product].units = getattr(source[product], "units", "1")
                    flags[product] = target.createVariable(f"{product}_provenance", "u1", ("time", "crop_tile", "lat", "lon"), fill_value=np.uint8(255), **kwargs)
                    for attr in source[f"{product}_provenance"].ncattrs():
                        if attr != "_FillValue": flags[product].setncattr(attr, source[f"{product}_provenance"].getncattr(attr))
                for time in range(240):
                    for product in PRODUCTS:
                        parent = source[product][time]
                        provenance = source[f"{product}_provenance"][time]
                        fields[product][time] = np.broadcast_to(parent, (3, *parent.shape))
                        flags[product][time] = np.broadcast_to(provenance, (3, *provenance.shape))
                    if time % 12 == 11: target.sync()
                target.product_status = "A2 dynamic three-crop-tile candidate; not a complete VIC parameter bundle"
                target.class_contract = "VIC classes 12 rainfed, 14 irrigated non-paddy, 15 irrigated paddy"
                target.inheritance_contract = "all three crop tiles exactly duplicate the A1 parent crop canopy"
                target.parent_source = str(args.parent.resolve())
        os.replace(temporary, args.output)
        payload = {
            "schema_version": 1,
            "status": "A2_dynamic_three_crop_tiles_complete",
            "scientific_status": "candidate pending invariance QA",
            "classes": {"12": "rainfed", "14": "irrigated non-paddy", "15": "irrigated paddy"},
            "parent": {"path": str(args.parent.resolve()), "sha256": sha256(args.parent)},
            "output": {"path": str(args.output.resolve()), "sha256": sha256(args.output)},
        }
        args.manifest.parent.mkdir(parents=True, exist_ok=True)
        args.manifest.write_text(json.dumps(payload, indent=2) + "\n")
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
