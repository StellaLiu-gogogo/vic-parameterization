#!/usr/bin/env python3
"""Assemble the complete Version A 16-class parameter bundle."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path

import netCDF4
import numpy as np

from vic_parameter.bundle import _copy_attributes


VEGETATION = frozenset(("Cv", "Nveg", "LAI", "fcanopy", "albedo", "root_depth", "root_fract", "overstory", "rarc", "rmin", "RGL", "rad_atten", "wind_atten", "trunk_ratio", "wind_h", "displacement", "veg_rough", "veg_class"))


def sha256(path: Path) -> str:
    digest=hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda:stream.read(8*1024*1024),b""): digest.update(block)
    return digest.hexdigest()


def copy_data(source, target, lat_chunk: int = 120) -> None:
    """Copy globally gridded variables without per-latitude write overhead."""
    if source.ndim == 0:
        target.assignValue(source.getValue()); return
    if source.dimensions[0] == "lat":
        for start in range(0, source.shape[0], lat_chunk):
            target[start:start + lat_chunk, ...] = source[start:start + lat_chunk, ...]
        return
    for index in range(source.shape[0]):
        target[index, ...] = source[index, ...]


def main() -> int:
    parser=argparse.ArgumentParser(); parser.add_argument("--mother",type=Path,required=True); parser.add_argument("--vegetation",type=Path,required=True); parser.add_argument("--output",type=Path,required=True); parser.add_argument("--manifest",type=Path,required=True); parser.add_argument("--compression-level",type=int,default=4); args=parser.parse_args()
    if args.output.exists() or args.manifest.exists(): raise FileExistsError("refusing to overwrite Version A bundle")
    partial=args.output.with_suffix(args.output.suffix+".partial")
    if partial.exists(): raise FileExistsError(f"stale partial exists: {partial}")
    args.output.parent.mkdir(parents=True,exist_ok=True); args.manifest.parent.mkdir(parents=True,exist_ok=True)
    with netCDF4.Dataset(args.mother) as mother, netCDF4.Dataset(args.vegetation) as vegetation:
        source_veg={name for name,var in mother.variables.items() if "veg_class" in var.dimensions}|{"Nveg"}
        if source_veg != VEGETATION:
            raise ValueError(f"unexpected vegetation variable set: missing={VEGETATION-source_veg}, extra={source_veg-VEGETATION}")
        if len(mother.dimensions["veg_class"])!=14 or len(vegetation.dimensions["veg_class"])!=16: raise ValueError("expected mother 14 classes and component 16 classes")
        coordinate_difference=max(float(np.max(np.abs(np.asarray(mother[name][:],dtype="f8")-np.asarray(vegetation[name][:],dtype="f8")),initial=0)) for name in ("lat","lon"))
        if coordinate_difference>1e-10: raise ValueError(f"coordinate mismatch {coordinate_difference}")
        with netCDF4.Dataset(partial,"w",format="NETCDF4") as output:
            for name,dimension in mother.dimensions.items():
                size=16 if name=="veg_class" else len(dimension); output.createDimension(name,None if dimension.isunlimited() else size)
            _copy_attributes(mother,output)
            output.product_family="VIC global 5 arc-minute HumanImpact Version A 16-class parameter bundle"
            output.assembly_mother=str(args.mother.resolve()); output.vegetation_component=str(args.vegetation.resolve())
            output.class_contract="1-11 natural; 12 rainfed crop; 13 urban; 14 irrigated non-paddy; 15 irrigated paddy; 16 bare"
            output.union_allocation="Cv epsilon 1e-12; annual forcing restores exact start-year Cv"
            for name,template in mother.variables.items():
                source=vegetation[name] if name in VEGETATION else template
                attribute_source=source
                fill=getattr(attribute_source,"_FillValue",None); options={}
                if template.ndim>0 and name not in mother.dimensions: options={"zlib":True,"complevel":args.compression_level,"shuffle":True}
                if fill is not None: options["fill_value"]=fill
                target=output.createVariable(name,template.dtype,template.dimensions,**options)
                _copy_attributes(attribute_source,target,skip={"_FillValue"})
                copy_data(source,target)
        os.replace(partial,args.output)
    payload={"schema_version":1,"status":"assembled_pending_B6_audit","variable_count":75,"veg_class_count":16,"coordinate_maximum_difference":coordinate_difference,"output":{"path":str(args.output.resolve()),"sha256":sha256(args.output)},"mother":{"path":str(args.mother.resolve()),"sha256":sha256(args.mother)},"vegetation":{"path":str(args.vegetation.resolve()),"sha256":sha256(args.vegetation)}}
    args.manifest.write_text(json.dumps(payload,indent=2)+"\n")
    return 0


if __name__=="__main__": raise SystemExit(main())
