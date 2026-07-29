#!/usr/bin/env python3
"""Stream annual global mosaics into dynamic and support-weighted static files."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from uuid import uuid4

import netCDF4
import numpy as np


PRODUCT_VARIABLE = {"MCD15A2H": "lai", "MOD13A1": "ndvi", "MCD43A3": "albedo_wsa"}
FLOAT_VARS = ("field", "weighted_subcell_days", "valid_temporal_days")


def _create(path: Path, *, dynamic: bool, lat: np.ndarray, lon: np.ndarray) -> netCDF4.Dataset:
    path.parent.mkdir(parents=True, exist_ok=True)
    root = netCDF4.Dataset(path, "w", format="NETCDF4")
    root.createDimension("time" if dynamic else "month", 240 if dynamic else 12)
    root.createDimension("veg_class", 16)
    root.createDimension("lat", len(lat)); root.createDimension("lon", len(lon))
    root.createVariable("lat", "f8", ("lat",))[:] = lat
    root.createVariable("lon", "f8", ("lon",))[:] = lon
    root.createVariable("veg_class", "i2", ("veg_class",))[:] = np.arange(1, 17)
    if dynamic:
        t = root.createVariable("time", "i4", ("time",))
        t.units = "months since 2003-01-01"; t.calendar = "standard"; t[:] = np.arange(240)
    else:
        root.createVariable("month", "i2", ("month",))[:] = np.arange(1, 13)
    return root


def _var(root, name, dtype="f4", fill=np.nan):
    first = "time" if "time" in root.dimensions else "month"
    chunks = (
        1,
        1,
        min(120, len(root.dimensions["lat"])),
        min(240, len(root.dimensions["lon"])),
    )
    return root.createVariable(
        name, dtype, (first, "veg_class", "lat", "lon"), fill_value=fill,
        zlib=True, complevel=4, shuffle=True, fletcher32=True,
        chunksizes=chunks,
    )


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--product", choices=sorted(PRODUCT_VARIABLE), required=True)
    p.add_argument("--first-year-file", type=Path, required=True)
    p.add_argument("--annual-pattern", required=True)
    p.add_argument("--dynamic-output", type=Path, required=True)
    p.add_argument("--static-output", type=Path, required=True)
    p.add_argument("--report", type=Path, required=True)
    p.add_argument("--lat-block", type=int, default=120)
    a = p.parse_args()
    for target in (a.dynamic_output, a.static_output, a.report):
        if target.exists(): raise FileExistsError(f"Refusing overwrite: {target}")
    paths = [a.first_year_file] + [
        Path(a.annual_pattern.format(product=a.product, year=y))
        for y in range(2004, 2023)
    ]
    missing = [str(x) for x in paths if not x.is_file()]
    if missing: raise FileNotFoundError(f"Missing annual mosaics: {missing}")
    variable = PRODUCT_VARIABLE[a.product]
    with netCDF4.Dataset(paths[0]) as src:
        lat=np.asarray(src["lat"][:]); lon=np.asarray(src["lon"][:])
    dtmp=a.dynamic_output.with_name(f".{a.dynamic_output.name}.{uuid4().hex}.tmp.nc")
    stmp=a.static_output.with_name(f".{a.static_output.name}.{uuid4().hex}.tmp.nc")
    try:
        dynamic=_create(dtmp,dynamic=True,lat=lat,lon=lon)
        static=_create(stmp,dynamic=False,lat=lat,lon=lon)
        dvars={}; svars={}
        for tier in ("strict","usable"):
            for kind in FLOAT_VARS:
                source = f"{variable}_{tier}" if kind=="field" else f"{kind}_{tier}"
                dvars[source]=_var(dynamic,source)
            svars[f"{variable}_{tier}"]=_var(static,f"{variable}_{tier}")
            svars[f"weighted_subcell_days_{tier}"]=_var(static,f"weighted_subcell_days_{tier}")
            svars[f"valid_temporal_days_{tier}"]=_var(static,f"valid_temporal_days_{tier}")
            svars[f"valid_year_count_{tier}"]=_var(static,f"valid_year_count_{tier}","u1",255)
        dynamic.product=a.product; dynamic.source_years="2003-2022"
        dynamic.temporal_form="dynamic monthly vegetation history"
        static.product=a.product; static.source_years="2003-2022"
        static.temporal_form="support-weighted 12-month climatology"
        for start in range(0,len(lat),a.lat_block):
            stop=min(start+a.lat_block,len(lat))
            accum={tier: {
                "num":np.zeros((12,16,stop-start,len(lon)),dtype="f8"),
                "support":np.zeros((12,16,stop-start,len(lon)),dtype="f8"),
                "days":np.zeros((12,16,stop-start,len(lon)),dtype="f8"),
                "count":np.zeros((12,16,stop-start,len(lon)),dtype="u1")
            } for tier in ("strict","usable")}
            for yi,path in enumerate(paths):
                with netCDF4.Dataset(path) as src:
                    for tier in ("strict","usable"):
                        field=np.asarray(src[f"{variable}_{tier}"][:,:,start:stop,:],dtype="f4")
                        support=np.asarray(src[f"weighted_subcell_days_{tier}"][:,:,start:stop,:],dtype="f4")
                        days=np.asarray(src[f"valid_temporal_days_{tier}"][:,:,start:stop,:],dtype="f4")
                        valid=np.isfinite(field); safe=np.where(valid,field,0); ws=np.where(valid,support,0)
                        base=yi*12
                        dvars[f"{variable}_{tier}"][base:base+12,:,start:stop,:]=field
                        dvars[f"weighted_subcell_days_{tier}"][base:base+12,:,start:stop,:]=support
                        dvars[f"valid_temporal_days_{tier}"][base:base+12,:,start:stop,:]=days
                        accum[tier]["num"] += safe*ws
                        accum[tier]["support"] += ws
                        accum[tier]["days"] += np.nan_to_num(days,nan=0)
                        accum[tier]["count"] += valid.astype("u1")
            for tier in ("strict","usable"):
                ac=accum[tier]; mean=np.full(ac["num"].shape,np.nan,dtype="f4")
                np.divide(ac["num"],ac["support"],out=mean,where=ac["support"]>0)
                svars[f"{variable}_{tier}"][:,:,start:stop,:]=mean
                svars[f"weighted_subcell_days_{tier}"][:,:,start:stop,:]=ac["support"].astype("f4")
                svars[f"valid_temporal_days_{tier}"][:,:,start:stop,:]=ac["days"].astype("f4")
                svars[f"valid_year_count_{tier}"][:,:,start:stop,:]=ac["count"]
            dynamic.sync(); static.sync()
        dynamic.close(); static.close()
        with netCDF4.Dataset(dtmp) as check:
            assert len(check.dimensions["time"])==240
        with netCDF4.Dataset(stmp) as check:
            assert len(check.dimensions["month"])==12
        os.replace(dtmp,a.dynamic_output); os.replace(stmp,a.static_output)
        a.report.parent.mkdir(parents=True,exist_ok=True)
        a.report.write_text(json.dumps({"product":a.product,"years":"2003-2022","dynamic_months":240,"static_months":12,"method":"streamed latitude blocks; static weighted_subcell_days"},indent=2)+"\n")
    except BaseException:
        try: dynamic.close()
        except Exception: pass
        try: static.close()
        except Exception: pass
        dtmp.unlink(missing_ok=True); stmp.unlink(missing_ok=True); raise
    return 0

if __name__=="__main__": raise SystemExit(main())
