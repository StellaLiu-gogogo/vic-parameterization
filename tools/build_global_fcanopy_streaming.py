#!/usr/bin/env python3
"""Stream global NDVI files into linear fcanopy without loading them in memory."""

from __future__ import annotations
import argparse, json, os
from pathlib import Path
from uuid import uuid4
import netCDF4
import numpy as np

def convert(source_path: Path, output_path: Path, first_dim: str, block: int):
    tmp=output_path.with_name(f".{output_path.name}.{uuid4().hex}.tmp.nc")
    output_path.parent.mkdir(parents=True,exist_ok=True)
    with netCDF4.Dataset(source_path) as src, netCDF4.Dataset(tmp,"w",format="NETCDF4") as dst:
        for name,dim in src.dimensions.items(): dst.createDimension(name,len(dim))
        chunks=(1,1,min(120,len(src.dimensions["lat"])),min(240,len(src.dimensions["lon"])))
        for name in src.dimensions:
            if name in src.variables:
                sv=src[name]; dv=dst.createVariable(name,sv.dtype,sv.dimensions)
                dv[:]=sv[:]
                for attr in sv.ncattrs():
                    if attr!="_FillValue": dv.setncattr(attr,sv.getncattr(attr))
        for tier in ("strict","usable"):
            ndvi=src[f"ndvi_{tier}"]
            out=dst.createVariable(
                f"fcanopy_{tier}","f4",ndvi.dimensions,fill_value=np.nan,
                zlib=True,complevel=4,shuffle=True,fletcher32=True,
                chunksizes=chunks,
            )
            for support_name in (f"weighted_subcell_days_{tier}",f"valid_temporal_days_{tier}",f"valid_year_count_{tier}"):
                if support_name in src.variables:
                    sv=src[support_name]
                    fill=sv.getncattr("_FillValue") if "_FillValue" in sv.ncattrs() else None
                    kw={"fill_value":fill} if fill is not None else {}
                    dv=dst.createVariable(support_name,sv.dtype,sv.dimensions,zlib=True,complevel=4,shuffle=True,fletcher32=True,chunksizes=chunks,**kw)
                    for start in range(0,len(src.dimensions["lat"]),block):
                        stop=min(start+block,len(src.dimensions["lat"]))
                        dv[:,:,start:stop,:]=sv[:,:,start:stop,:]
            for start in range(0,len(src.dimensions["lat"]),block):
                stop=min(start+block,len(src.dimensions["lat"]))
                values=np.asarray(ndvi[:,:,start:stop,:],dtype="f4")
                fc=np.clip((values-0.1)/0.7,0.01,1.0).astype("f4")
                fc[:,15,:,:]=0.0
                out[:,:,start:stop,:]=fc
        dst.title="Global linear fcanopy derived from MOD13A1 NDVI"
        dst.formula="fcanopy = clip((NDVI - 0.1) / 0.7, 0.01, 1.0); VIC class 16 = 0"
        dst.source=str(source_path.resolve())
        dst.temporal_form=first_dim
    with netCDF4.Dataset(tmp) as check:
        assert first_dim in check.dimensions
    os.replace(tmp,output_path)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--dynamic-ndvi",type=Path,required=True); p.add_argument("--static-ndvi",type=Path,required=True)
    p.add_argument("--dynamic-output",type=Path,required=True); p.add_argument("--static-output",type=Path,required=True)
    p.add_argument("--report",type=Path,required=True); p.add_argument("--lat-block",type=int,default=120); a=p.parse_args()
    for x in (a.dynamic_output,a.static_output,a.report):
        if x.exists(): raise FileExistsError(x)
    token=uuid4().hex
    dynamic_tmp=a.dynamic_output.with_name(f".{a.dynamic_output.name}.{token}.staged.nc")
    static_tmp=a.static_output.with_name(f".{a.static_output.name}.{token}.staged.nc")
    report_tmp=a.report.with_name(f".{a.report.name}.{token}.tmp")
    try:
        convert(a.dynamic_ndvi,dynamic_tmp,"time",a.lat_block)
        convert(a.static_ndvi,static_tmp,"month",a.lat_block)
        a.report.parent.mkdir(parents=True,exist_ok=True)
        report_tmp.write_text(json.dumps({"formula":"linear NDVI; no square","bare_class_16":0,"dynamic_months":240,"static_months":12},indent=2)+"\n")
        os.replace(dynamic_tmp,a.dynamic_output)
        os.replace(static_tmp,a.static_output)
        os.replace(report_tmp,a.report)
    except BaseException:
        dynamic_tmp.unlink(missing_ok=True)
        static_tmp.unlink(missing_ok=True)
        report_tmp.unlink(missing_ok=True)
        raise

if __name__=="__main__": main()
