#!/usr/bin/env python3
"""Build and audit union-aware initial Cv/Nveg for the Version A bundle."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import netCDF4
import numpy as np

from vic_parameter.human_impact.activity_masks import add_union_allocation_placeholders


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--start-cv", type=Path, required=True)
    parser.add_argument("--activity-mask", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--epsilon", type=float, default=1e-12)
    parser.add_argument("--row-chunk", type=int, default=120)
    args = parser.parse_args()
    if args.output.exists() or args.manifest.exists():
        raise FileExistsError("refusing to overwrite B4 allocation output")
    args.output.parent.mkdir(parents=True, exist_ok=True); args.manifest.parent.mkdir(parents=True, exist_ok=True)
    partial = args.output.with_suffix(args.output.suffix + ".partial")
    placeholder_cells = placeholder_tiles = 0; maximum_cell_adjustment = 0.0; maximum_closure_error = 0.0
    maximum_normalization_adjustment = 0.0
    try:
        with netCDF4.Dataset(args.start_cv) as initial, netCDF4.Dataset(args.activity_mask) as masks, netCDF4.Dataset(partial, "w", format="NETCDF4") as target:
            nlat, nlon = len(initial.dimensions["lat"]), len(initial.dimensions["lon"])
            target.createDimension("veg_class", 16); target.createDimension("lat", nlat); target.createDimension("lon", nlon)
            classes = target.createVariable("veg_class", "i2", ("veg_class",)); classes[:] = np.arange(1, 17)
            classes.class_names = initial["veg_class"].class_names
            for name in ("lat", "lon"):
                src=initial[name]; dst=target.createVariable(name,src.dtype,(name,)); dst[:]=src[:]
                dst.setncatts({key:src.getncattr(key) for key in src.ncattrs() if key != "_FillValue"})
            common=dict(zlib=True,complevel=4,shuffle=True,fletcher32=True)
            cv_out=target.createVariable("Cv","f8",("veg_class","lat","lon"),fill_value=np.nan,chunksizes=(2,min(args.row_chunk,nlat),min(720,nlon)),**common)
            nveg_out=target.createVariable("Nveg","i2",("lat","lon"),fill_value=-1,chunksizes=(min(args.row_chunk,nlat),min(720,nlon)),**common)
            union_out=target.createVariable("class_union_bits","u2",("lat","lon"),chunksizes=(min(args.row_chunk,nlat),min(720,nlon)),**common)
            placeholder_out=target.createVariable("allocation_placeholder_bits","u2",("lat","lon"),chunksizes=(min(args.row_chunk,nlat),min(720,nlon)),**common)
            for row0 in range(0,nlat,args.row_chunk):
                row1=min(row0+args.row_chunk,nlat)
                start=np.ma.asarray(initial["Cv"][:,row0:row1,:]).astype("f8").filled(np.nan)
                bits=np.asarray(masks["class_union_bits"][row0:row1,:],dtype="u2")
                union=np.stack([(bits & np.uint16(1<<i)) != 0 for i in range(16)])
                active=union.any(axis=0)
                start_sum=np.nansum(start,axis=0)
                normalized=start.copy()
                normalized[:,active] /= start_sum[active]
                maximum_normalization_adjustment=max(
                    maximum_normalization_adjustment,
                    float(np.nanmax(np.abs(normalized-start),initial=0)),
                )
                result=add_union_allocation_placeholders(normalized,union,args.epsilon)
                missing=union & ~(normalized>0); placeholder_bits=np.zeros(bits.shape,dtype="u2")
                for i in range(16): placeholder_bits |= missing[i].astype("u2") << i
                closure=np.nansum(result,axis=0)
                maximum_closure_error=max(maximum_closure_error,float(np.max(np.abs(closure[active]-1),initial=0)))
                adjustment=missing.sum(axis=0)*args.epsilon; maximum_cell_adjustment=max(maximum_cell_adjustment,float(adjustment.max(initial=0)))
                placeholder_cells+=int(np.count_nonzero(placeholder_bits)); placeholder_tiles+=int(missing.sum())
                cv_out[:,row0:row1,:]=result
                nveg=np.full(bits.shape,-1,dtype="i2"); nveg[active]=np.sum(union[:15,active],axis=0)
                nveg_out[row0:row1,:]=nveg; union_out[row0:row1,:]=bits; placeholder_out[row0:row1,:]=placeholder_bits
            target.allocation_epsilon=args.epsilon
            target.cv_semantics="2003 Cv with union-allocation epsilon; first annual forcing restores exact 2003 Cv"
            target.nveg_semantics="count of 2003-2022 union-active non-bare classes 1-15"
        partial.replace(args.output)
    except BaseException:
        partial.unlink(missing_ok=True); raise
    payload={"schema_version":1,"status":"pass" if maximum_closure_error<=1e-12 else "fail","epsilon":args.epsilon,"placeholder_cells":placeholder_cells,"placeholder_tiles":placeholder_tiles,"maximum_normalization_adjustment":maximum_normalization_adjustment,"maximum_cell_placeholder_adjustment":maximum_cell_adjustment,"maximum_closure_error":maximum_closure_error,"output":{"path":str(args.output.resolve()),"sha256":sha256(args.output)},"start_cv":{"path":str(args.start_cv.resolve()),"sha256":sha256(args.start_cv)},"activity_mask":{"path":str(args.activity_mask.resolve()),"sha256":sha256(args.activity_mask)}}
    args.manifest.write_text(json.dumps(payload,indent=2)+"\n")
    if payload["status"] != "pass": raise RuntimeError("B4 allocation closure QA failed")
    return 0


if __name__ == "__main__": raise SystemExit(main())
