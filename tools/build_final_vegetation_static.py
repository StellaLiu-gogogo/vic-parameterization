#!/usr/bin/env python3
"""Build 12-month static climatology directly from approved gap-filled dynamics."""

from __future__ import annotations
import argparse, json, os
from pathlib import Path
from uuid import uuid4
import netCDF4
import numpy as np

LIMITS={"lai":(0.,10.),"ndvi":(-1.,1.),"fcanopy":(0.,1.)}

def copy_coord(src,dst,name):
    sv=src[name]; dv=dst.createVariable(name,sv.dtype,sv.dimensions); dv[:]=sv[:]
    for attr in sv.ncattrs():
        if attr != "_FillValue": dv.setncattr(attr,sv.getncattr(attr))

def main():
    p=argparse.ArgumentParser(); p.add_argument("--dynamic",type=Path,required=True)
    p.add_argument("--product",choices=LIMITS,required=True); p.add_argument("--output",type=Path,required=True)
    p.add_argument("--report",type=Path,required=True); p.add_argument("--lat-block",type=int,default=120); a=p.parse_args()
    if a.output.exists() or a.report.exists(): raise FileExistsError("refusing to overwrite")
    token=uuid4().hex; tmp=a.output.with_name(f".{a.output.name}.{token}.tmp.nc"); dst=None
    low,high=LIMITS[a.product]; minimum=np.inf; maximum=-np.inf; invalid=missing=valid=0
    try:
        with netCDF4.Dataset(a.dynamic) as src:
            if len(src.dimensions["time"]) != 240: raise ValueError("expected 240 months")
            a.output.parent.mkdir(parents=True,exist_ok=True); dst=netCDF4.Dataset(tmp,"w",format="NETCDF4")
            dst.createDimension("month",12)
            for name in ("veg_class","lat","lon"): dst.createDimension(name,len(src.dimensions[name]))
            mv=dst.createVariable("month","u1",("month",)); mv[:]=np.arange(1,13,dtype="u1")
            for name in ("veg_class","lat","lon"): copy_coord(src,dst,name)
            nlat=len(src.dimensions["lat"]); nlon=len(src.dimensions["lon"])
            out=dst.createVariable(a.product,"f4",("month","veg_class","lat","lon"),fill_value=np.nan,
                zlib=True,complevel=4,shuffle=True,fletcher32=True,chunksizes=(1,1,min(120,nlat),min(480,nlon)))
            for month in range(12):
                indices=np.arange(month,240,12)
                for k in range(len(src.dimensions["veg_class"])):
                    for start in range(0,nlat,a.lat_block):
                        stop=min(start+a.lat_block,nlat)
                        values=np.asarray(np.ma.filled(src[a.product][indices,k,start:stop,:],np.nan),dtype="f4")
                        field=np.nanmean(values,axis=0,dtype="f8").astype("f4")
                        finite=np.isfinite(field); valid += int(finite.sum()); missing += int((~finite).sum())
                        invalid += int((finite&((field<low)|(field>high))).sum())
                        if finite.any(): minimum=min(minimum,float(field[finite].min())); maximum=max(maximum,float(field[finite].max()))
                        out[month,k,start:stop,:]=field
                dst.sync()
            dst.product_status="final approved static climatology"
            dst.dynamic_source=str(a.dynamic.resolve()); dst.temporal_aggregation="arithmetic mean of 20 gap-filled values for each calendar month"
            dst.source_period="2003-2022"; dst.close(); dst=None
        with netCDF4.Dataset(tmp) as check:
            if not check[a.product].filters().get("zlib"): raise ValueError("output not compressed")
        os.replace(tmp,a.output)
        report={"status":"final_approved_static_product","product":a.product,"dynamic_source":str(a.dynamic.resolve()),
            "output":str(a.output.resolve()),"months":12,"source_years":20,"valid_values":valid,
            "missing_values":missing,"out_of_physical_range":invalid,
            "minimum":None if not np.isfinite(minimum) else minimum,"maximum":None if not np.isfinite(maximum) else maximum,
            "fcanopy_note":"averaged after monthly NDVI conversion and clipping" if a.product=="fcanopy" else None}
        a.report.parent.mkdir(parents=True,exist_ok=True); tmpr=a.report.with_name(f".{a.report.name}.{token}.tmp")
        tmpr.write_text(json.dumps(report,indent=2)+"\n"); os.replace(tmpr,a.report)
    except BaseException:
        if dst is not None: dst.close()
        tmp.unlink(missing_ok=True); raise

if __name__=="__main__": main()
