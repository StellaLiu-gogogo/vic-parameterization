#!/usr/bin/env python3
"""Create final annual and static Cv after an approved small-fraction threshold."""

from __future__ import annotations
import argparse, json, os
from pathlib import Path
from uuid import uuid4
import netCDF4
import numpy as np
from vic_parameter.landcover import threshold_and_normalize_cv


def data_var(root, name, dims, dtype="f4", fill=np.nan):
    chunks={4:(1,1,120,480),3:(1,120,480),2:(120,480)}[len(dims)]
    return root.createVariable(name,dtype,dims,fill_value=fill,zlib=True,complevel=4,
        shuffle=True,fletcher32=True,chunksizes=chunks)


def copy_coord(src,dst,name):
    sv=src[name]; dv=dst.createVariable(name,sv.dtype,sv.dimensions); dv[:]=sv[:]
    for attr in sv.ncattrs():
        if attr != "_FillValue": dv.setncattr(attr,sv.getncattr(attr))


def main():
    p=argparse.ArgumentParser(); p.add_argument("--input",type=Path,required=True)
    p.add_argument("--threshold",type=float,required=True)
    p.add_argument("--dynamic-output",type=Path,required=True)
    p.add_argument("--static-output",type=Path,required=True)
    p.add_argument("--report",type=Path,required=True); p.add_argument("--lat-block",type=int,default=120)
    a=p.parse_args()
    if a.threshold < 0 or any(x.exists() for x in (a.dynamic_output,a.static_output,a.report)):
        raise ValueError("threshold must be nonnegative and outputs must not exist")
    token=uuid4().hex; dtmp=a.dynamic_output.with_name(f".{a.dynamic_output.name}.{token}.tmp.nc")
    stmp=a.static_output.with_name(f".{a.static_output.name}.{token}.tmp.nc")
    dst=sroot=None
    try:
        with netCDF4.Dataset(a.input) as src:
            ny,nc,nlat,nlon=src["Cv"].shape
            a.dynamic_output.parent.mkdir(parents=True,exist_ok=True)
            dst=netCDF4.Dataset(dtmp,"w",format="NETCDF4")
            for name,dim in src.dimensions.items(): dst.createDimension(name,len(dim))
            for name in ("year","veg_class","lat","lon"): copy_coord(src,dst,name)
            out=data_var(dst,"Cv",src["Cv"].dimensions)
            valid_out=data_var(dst,"valid_fraction",src["valid_fraction"].dimensions)
            numerator=np.zeros((nc,nlat,nlon),dtype="f4")
            support=np.zeros((nlat,nlon),dtype="f4"); year_count=np.zeros((nlat,nlon),dtype="u1")
            years=[]
            for y in range(ny):
                maxerr=0.; active_count=0; removed=0
                for start in range(0,nlat,a.lat_block):
                    stop=min(start+a.lat_block,nlat)
                    raw=np.asarray(np.ma.filled(src["Cv"][y,:,start:stop,:],np.nan),dtype="f4")
                    normalized=threshold_and_normalize_cv(raw,a.threshold)
                    valid=np.asarray(np.ma.filled(src["valid_fraction"][y,start:stop,:],np.nan),dtype="f4")
                    out[y,:,start:stop,:]=normalized; valid_out[y,start:stop,:]=valid
                    active=np.isfinite(normalized).any(axis=0)
                    closure=np.nansum(normalized,axis=0)
                    if active.any(): maxerr=max(maxerr,float(np.abs(closure[active]-1).max()))
                    active_count += int(active.sum()); removed += int((np.isfinite(raw)&(raw>0)&(raw<=a.threshold)).sum())
                    weight=np.where(np.isfinite(valid)&(valid>0)&active,valid,0).astype("f4")
                    numerator[:,start:stop,:] += np.nan_to_num(normalized,nan=0)*weight
                    support[start:stop,:] += weight; year_count[start:stop,:] += weight>0
                years.append({"year_index":y,"active_cells":active_count,
                              "removed_positive_class_fractions":removed,"maximum_closure_error":maxerr})
                dst.sync()
            dst.title="Annual dynamic MODIS Cv after approved threshold and renormalization"
            dst.small_fraction_rule=f"retain Cv > {a.threshold}; set others to zero; renormalize per year and grid cell"
            dst.threshold=a.threshold; dst.normalization="retained annual class fractions sum to one"
            dst.close(); dst=None
            sroot=netCDF4.Dataset(stmp,"w",format="NETCDF4")
            for name in ("veg_class","lat","lon"):
                sroot.createDimension(name,len(src.dimensions[name])); copy_coord(src,sroot,name)
            scv=data_var(sroot,"Cv",("veg_class","lat","lon")); equiv=data_var(sroot,"valid_year_equivalents",("lat","lon"))
            count=data_var(sroot,"valid_year_count",("lat","lon"),"u1",np.uint8(255))
            static=np.full(numerator.shape,np.nan,dtype="f4")
            np.divide(numerator,support,out=static,where=support>0)
            # Threshold once more after temporal averaging so static nveg obeys the same rule.
            static=threshold_and_normalize_cv(static,a.threshold)
            scv[:]=static; equiv[:]=support; count[:]=year_count
            active=np.isfinite(static).any(axis=0); closure=np.nansum(static,axis=0)
            static_error=float(np.abs(closure[active]-1).max())
            sroot.title="2003-2022 static MODIS Cv after approved threshold and renormalization"
            sroot.small_fraction_rule=f"annual Cv > {a.threshold}; weighted climatology; static Cv > {a.threshold}; renormalize"
            sroot.threshold=a.threshold; sroot.close(); sroot=None
        for path in (dtmp,stmp):
            with netCDF4.Dataset(path) as check:
                if not check["Cv"].filters().get("zlib"): raise ValueError("Cv not compressed")
        os.replace(dtmp,a.dynamic_output); os.replace(stmp,a.static_output)
        report={"status":"final_cv_candidate","threshold":a.threshold,"comparison":"strictly greater than",
            "annual_normalization":True,"static_normalization":True,"years":years,
            "static_active_cells":int(active.sum()),"static_maximum_closure_error":static_error,
            "dynamic_output":str(a.dynamic_output.resolve()),"static_output":str(a.static_output.resolve())}
        a.report.parent.mkdir(parents=True,exist_ok=True); tmp=a.report.with_name(f".{a.report.name}.{token}.tmp")
        tmp.write_text(json.dumps(report,indent=2)+"\n"); os.replace(tmp,a.report)
    except BaseException:
        if dst is not None: dst.close()
        if sroot is not None: sroot.close()
        dtmp.unlink(missing_ok=True); stmp.unlink(missing_ok=True); raise

if __name__=="__main__": main()
