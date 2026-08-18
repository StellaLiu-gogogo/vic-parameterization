#!/usr/bin/env python3
"""Assemble the B4 static 16-class vegetation component."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import netCDF4
import numpy as np


MONTHLY = ("LAI", "fcanopy", "albedo", "displacement", "veg_rough")
ROOT = ("root_depth", "root_fract")
LIBRARY = ("overstory", "rarc", "rmin", "RGL", "rad_atten", "wind_atten", "trunk_ratio", "wind_h")
CROP_CLASSES = {11: 0, 13: 1, 14: 2}  # human zero-based class -> B2 crop tile
NATURAL_CLASSES = {**{i: i for i in range(11)}, 12: 12, 15: 13}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def filled(variable, key) -> np.ndarray:
    return np.ma.asarray(variable[key]).astype("f8").filled(np.nan)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--natural-bundle", type=Path, required=True)
    parser.add_argument("--allocation", type=Path, required=True)
    parser.add_argument("--crop-dynamic", type=Path, required=True)
    parser.add_argument("--crop-parent", type=Path, required=True)
    parser.add_argument("--crop-static", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--row-chunk", type=int, default=120)
    args = parser.parse_args()
    if args.output.exists() or args.manifest.exists():
        raise FileExistsError("refusing to overwrite B4 static vegetation component")
    args.output.parent.mkdir(parents=True, exist_ok=True); args.manifest.parent.mkdir(parents=True, exist_ok=True)
    partial = args.output.with_suffix(args.output.suffix + ".partial")
    missing_counts = {name: 0 for name in MONTHLY + ROOT + LIBRARY}
    coordinate_maximum_difference = 0.0
    try:
        with (
            netCDF4.Dataset(args.natural_bundle) as natural,
            netCDF4.Dataset(args.allocation) as allocation,
            netCDF4.Dataset(args.crop_dynamic) as crop_dynamic,
            netCDF4.Dataset(args.crop_parent) as crop_parent,
            netCDF4.Dataset(args.crop_static) as crop_static,
            netCDF4.Dataset(partial, "w", format="NETCDF4") as target,
        ):
            nlat, nlon = len(allocation.dimensions["lat"]), len(allocation.dimensions["lon"])
            for source in (natural, crop_dynamic, crop_parent, crop_static):
                for coordinate in ("lat", "lon"):
                    reference = np.asarray(allocation[coordinate][:], dtype="f8")
                    candidate = np.asarray(source[coordinate][:], dtype="f8")
                    if reference.shape != candidate.shape:
                        raise ValueError("component coordinate shapes differ")
                    difference = float(np.max(np.abs(reference - candidate), initial=0))
                    coordinate_maximum_difference = max(coordinate_maximum_difference, difference)
                    if difference > 1e-10:
                        raise ValueError(f"component {coordinate} coordinates differ by {difference}")
            if not np.array_equal(crop_dynamic["crop_tile"][:], [12, 14, 15]) or not np.array_equal(crop_static["crop_tile"][:], [12, 14, 15]):
                raise ValueError("unexpected crop tile order")
            target.createDimension("veg_class", 16); target.createDimension("month", 12)
            target.createDimension("root_zone", 3); target.createDimension("lat", nlat); target.createDimension("lon", nlon)
            vc=target.createVariable("veg_class","i2",("veg_class",)); vc[:]=np.arange(1,17); vc.class_names=allocation["veg_class"].class_names
            target.createVariable("month","i1",("month",))[:]=np.arange(1,13)
            target.createVariable("root_zone","i1",("root_zone",))[:]=np.arange(1,4)
            for name in ("lat","lon"):
                src=allocation[name]; dst=target.createVariable(name,src.dtype,(name,)); dst[:]=src[:]
                dst.setncatts({key:src.getncattr(key) for key in src.ncattrs() if key != "_FillValue"})
            common=dict(zlib=True,complevel=4,shuffle=True,fletcher32=True)
            cv=target.createVariable("Cv","f8",("veg_class","lat","lon"),fill_value=np.nan,chunksizes=(2,min(args.row_chunk,nlat),min(720,nlon)),**common)
            nveg=target.createVariable("Nveg","i2",("lat","lon"),fill_value=-1,chunksizes=(min(args.row_chunk,nlat),min(720,nlon)),**common)
            union_bits=target.createVariable("class_union_bits","u2",("lat","lon"),chunksizes=(min(args.row_chunk,nlat),min(720,nlon)),**common)
            monthly={name:target.createVariable(name,"f8",("veg_class","month","lat","lon"),fill_value=np.nan,chunksizes=(2,1,min(args.row_chunk,nlat),min(720,nlon)),**common) for name in MONTHLY}
            roots={name:target.createVariable(name,"f8",("veg_class","root_zone","lat","lon"),fill_value=np.nan,chunksizes=(2,3,min(args.row_chunk,nlat),min(720,nlon)),**common) for name in ROOT}
            library={name:target.createVariable(name,"f8",("veg_class","lat","lon"),fill_value=np.nan,chunksizes=(2,min(args.row_chunk,nlat),min(720,nlon)),**common) for name in LIBRARY}

            for row0 in range(0,nlat,args.row_chunk):
                row1=min(row0+args.row_chunk,nlat)
                bits=np.asarray(allocation["class_union_bits"][row0:row1,:],dtype="u2")
                cv[:,row0:row1,:]=allocation["Cv"][:,row0:row1,:]
                nveg[row0:row1,:]=allocation["Nveg"][row0:row1,:]
                union_bits[row0:row1,:]=bits
                for human,natural_class in NATURAL_CLASSES.items():
                    mask=(bits & np.uint16(1<<human)) != 0
                    for name in MONTHLY:
                        block=filled(natural[name],(natural_class,slice(None),slice(row0,row1),slice(None)))
                        block[:,~mask]=np.nan; missing_counts[name]+=int(np.sum(mask[None] & ~np.isfinite(block)))
                        monthly[name][human,:,row0:row1,:]=block
                    for name in ROOT:
                        block=filled(natural[name],(natural_class,slice(None),slice(row0,row1),slice(None)))
                        block[:,~mask]=np.nan
                        missing_counts[name]+=int(np.sum(mask[None] & ~np.isfinite(block)))
                        roots[name][human,:,row0:row1,:]=block
                    for name in LIBRARY:
                        block=filled(natural[name],(natural_class,slice(row0,row1),slice(None)))
                        block[~mask]=np.nan; missing_counts[name]+=int(np.sum(mask & ~np.isfinite(block)))
                        library[name][human,row0:row1,:]=block
                crop_canopy = {}
                for name in ("LAI", "fcanopy", "albedo"):
                    source_name = "lai" if name == "LAI" else name
                    values = np.ma.asarray(crop_parent[source_name][:, row0:row1, :]).astype("f4").filled(np.nan)
                    crop_canopy[name] = np.nanmean(values.reshape(20, 12, row1 - row0, nlon), axis=0)
                for human,tile in CROP_CLASSES.items():
                    mask=(bits & np.uint16(1<<human)) != 0
                    for name in ("LAI","fcanopy","albedo"):
                        block=crop_canopy[name].copy()
                        block[:,~mask]=np.nan; missing_counts[name]+=int(np.sum(mask[None] & ~np.isfinite(block)))
                        monthly[name][human,:,row0:row1,:]=block
                    for name in ("displacement","veg_rough"):
                        block=filled(crop_static[name],(slice(None),tile,slice(row0,row1),slice(None)))
                        block[:,~mask]=np.nan; missing_counts[name]+=int(np.sum(mask[None] & ~np.isfinite(block)))
                        monthly[name][human,:,row0:row1,:]=block
                    for name in ROOT:
                        block=filled(crop_static[name],(tile,slice(None),slice(row0,row1),slice(None)))
                        block[:,~mask]=np.nan; missing_counts[name]+=int(np.sum(mask[None] & ~np.isfinite(block)))
                        roots[name][human,:,row0:row1,:]=block
                    for name in LIBRARY:
                        block=filled(crop_static[name],(tile,slice(row0,row1),slice(None)))
                        block[~mask]=np.nan; missing_counts[name]+=int(np.sum(mask & ~np.isfinite(block)))
                        library[name][human,row0:row1,:]=block
                target.sync()
            target.product_status="B4 complete 16-class static vegetation component; pending B5 QA"
            target.class_mapping="natural 1-11; crop 12; urban 13; crop 14-15; natural bare 14 mapped to human 16"
            target.allocation_source=str(args.allocation.resolve())
            target.crop_canopy_climatology="calendar-month mean of B2 dynamic 2003-2022"
        partial.replace(args.output)
    except BaseException:
        partial.unlink(missing_ok=True); raise
    failures={name:value for name,value in missing_counts.items() if value}
    payload={"schema_version":1,"status":"pass" if not failures else "fail","coordinate_tolerance":1e-10,"coordinate_maximum_difference":coordinate_maximum_difference,"missing_allocated_values":missing_counts,"failures":failures,"output":{"path":str(args.output.resolve()),"sha256":sha256(args.output)},"sources":{name:{"path":str(path.resolve()),"sha256":sha256(path)} for name,path in {"natural_bundle":args.natural_bundle,"allocation":args.allocation,"crop_dynamic":args.crop_dynamic,"crop_parent":args.crop_parent,"crop_static":args.crop_static}.items()}}
    args.manifest.write_text(json.dumps(payload,indent=2)+"\n")
    if failures: raise RuntimeError(f"B4 static vegetation has missing allocated values: {failures}")
    return 0


if __name__ == "__main__": raise SystemExit(main())
