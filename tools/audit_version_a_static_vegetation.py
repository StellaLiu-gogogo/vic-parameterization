#!/usr/bin/env python3
"""Run B5 hard QA on the Version A 16-class static vegetation component."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import netCDF4
import numpy as np


MONTHLY_LIMITS = {"LAI": (0.0, 20.0), "fcanopy": (0.0, 1.0), "albedo": (0.0, 1.0), "displacement": (0.0, np.inf), "veg_rough": (0.0, np.inf)}
LIBRARY = ("overstory", "rarc", "rmin", "RGL", "rad_atten", "wind_atten", "trunk_ratio", "wind_h")


def data(variable, key) -> np.ndarray:
    return np.ma.asarray(variable[key]).astype("f8").filled(np.nan)


def main() -> int:
    parser=argparse.ArgumentParser(); parser.add_argument("--input",type=Path,required=True); parser.add_argument("--report",type=Path,required=True); parser.add_argument("--row-chunk",type=int,default=120); args=parser.parse_args()
    if args.report.exists(): raise FileExistsError("refusing to overwrite B5 report")
    checks={}; metrics={"missing":{},"out_of_range":{}}; crop_identity={name:True for name in MONTHLY_LIMITS}|{name:True for name in ("root_depth","root_fract")+LIBRARY}
    with netCDF4.Dataset(args.input) as d:
        checks["class_axis"]=bool(np.array_equal(d["veg_class"][:],np.arange(1,17)))
        nlat=len(d.dimensions["lat"])
        closure_max=0.0; positive_union_mismatch=0; nveg_mismatch=0; bare_root_nonzero=0; root_closure_max=0.0
        for name in MONTHLY_LIMITS: metrics["missing"][name]=0; metrics["out_of_range"][name]=0
        for name in ("root_depth","root_fract")+LIBRARY: metrics["missing"][name]=0
        for row0 in range(0,nlat,args.row_chunk):
            row1=min(row0+args.row_chunk,nlat); bits=np.asarray(d["class_union_bits"][row0:row1],dtype="u2")
            union=np.stack([(bits&(1<<i))!=0 for i in range(16)]); active=bits!=0
            cv=data(d["Cv"],(slice(None),slice(row0,row1),slice(None))); closure=np.nansum(cv,axis=0)
            closure_max=max(closure_max,float(np.max(np.abs(closure[active]-1),initial=0)))
            positive_union_mismatch+=int(np.count_nonzero((cv>0)!=union))
            expected_nveg=np.sum(union[:15],axis=0); nveg=np.ma.filled(d["Nveg"][row0:row1],-1)
            nveg_mismatch+=int(np.count_nonzero(active&(nveg!=expected_nveg)))
            for name,(lower,upper) in MONTHLY_LIMITS.items():
                values=data(d[name],(slice(None),slice(None),slice(row0,row1),slice(None)))
                required=np.broadcast_to(union[:,None],values.shape)
                metrics["missing"][name]+=int(np.sum(required&~np.isfinite(values)))
                metrics["out_of_range"][name]+=int(np.sum(required&np.isfinite(values)&((values<lower)|(values>upper))))
                common=union[11]&union[13]&union[14]
                if common.any(): crop_identity[name]&=bool(np.array_equal(values[11,:,common],values[13,:,common],equal_nan=True) and np.array_equal(values[11,:,common],values[14,:,common],equal_nan=True))
            roots={name:data(d[name],(slice(None),slice(None),slice(row0,row1),slice(None))) for name in ("root_depth","root_fract")}
            for name,values in roots.items():
                required=np.broadcast_to(union[:,None],values.shape); metrics["missing"][name]+=int(np.sum(required&~np.isfinite(values)))
                common=union[11]&union[13]&union[14]
                if common.any(): crop_identity[name]&=bool(np.array_equal(values[11,:,common],values[13,:,common],equal_nan=True) and np.array_equal(values[11,:,common],values[14,:,common],equal_nan=True))
            nonbare=union[:15]; fractions=roots["root_fract"][:15]; sums=np.nansum(fractions,axis=1)
            root_closure_max=max(root_closure_max,float(np.max(np.abs(sums[nonbare]-1),initial=0)))
            bare=union[15]; bare_root_nonzero+=int(np.count_nonzero(roots["root_depth"][15,:,bare]))+int(np.count_nonzero(roots["root_fract"][15,:,bare]))
            for name in LIBRARY:
                values=data(d[name],(slice(None),slice(row0,row1),slice(None))); metrics["missing"][name]+=int(np.sum(union&~np.isfinite(values)))
                common=union[11]&union[13]&union[14]
                if common.any(): crop_identity[name]&=bool(np.array_equal(values[11,common],values[13,common],equal_nan=True) and np.array_equal(values[11,common],values[14,common],equal_nan=True))
        checks.update({"cv_closure":closure_max<=1e-12,"positive_mask_equals_union":positive_union_mismatch==0,"nveg_union_count":nveg_mismatch==0,"allocated_fields_complete":all(v==0 for v in metrics["missing"].values()),"physical_ranges":all(v==0 for v in metrics["out_of_range"].values()),"nonbare_root_closure":root_closure_max<=1e-6,"bare_roots_zero":bare_root_nonzero==0,"crop_identity_on_common_union":all(crop_identity.values())})
    failed=[name for name,value in checks.items() if not value]
    payload={"schema_version":1,"status":"pass" if not failed else "fail","checks":checks,"failed_checks":failed,"metrics":metrics,"cv_closure_maximum_error":closure_max,"positive_union_mismatch":positive_union_mismatch,"nveg_mismatch":nveg_mismatch,"root_closure_maximum_error":root_closure_max,"bare_root_nonzero":bare_root_nonzero,"crop_identity":crop_identity,"input":str(args.input.resolve())}
    args.report.parent.mkdir(parents=True,exist_ok=True); args.report.write_text(json.dumps(payload,indent=2)+"\n")
    if failed: raise RuntimeError(f"B5 static QA failed: {failed}")
    return 0


if __name__=="__main__": raise SystemExit(main())
