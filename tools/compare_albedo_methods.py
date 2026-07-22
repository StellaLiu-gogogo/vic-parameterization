#!/usr/bin/env python3
"""Compare Dropper-compatible and MCD43-own-QA class-conditioned albedo."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cartopy.crs as ccrs
import matplotlib.pyplot as plt
import numpy as np
import xarray as xr

from vic_parameter.modis.albedo_methods import aggregate_dropper_albedo
from vic_parameter.netcdf import write_netcdf_atomic


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--albedo", type=Path, required=True)
    parser.add_argument("--lai", type=Path, required=True)
    parser.add_argument("--land-cover", type=Path, required=True)
    parser.add_argument("--own-qa", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--map", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--oversample", type=int, default=20)
    args = parser.parse_args()
    for path in (args.output, args.map, args.report):
        if path.exists(): raise FileExistsError(path)
    dropper = aggregate_dropper_albedo(args.albedo, args.lai, args.land_cover, oversample=args.oversample)
    with xr.open_dataset(args.own_qa) as source:
        own = source.albedo_wsa_usable.load()
    dropper, own = xr.align(dropper, own, join="exact")
    difference = dropper.albedo_wsa_dropper - own
    common = np.isfinite(difference.values)
    values = difference.values[common]
    statistics = {
        "common_class_cells": int(common.sum()),
        "dropper_class_cells": int(dropper.albedo_wsa_dropper.count()),
        "mcd43_own_qa_class_cells": int(own.count()),
        "mean_difference_dropper_minus_own": float(values.mean()) if values.size else None,
        "mean_absolute_difference": float(np.abs(values).mean()) if values.size else None,
        "p95_absolute_difference": float(np.quantile(np.abs(values), 0.95)) if values.size else None,
        "maximum_absolute_difference": float(np.abs(values).max()) if values.size else None,
    }
    result = dropper.assign(albedo_wsa_own_qa=own, difference= difference)
    result.attrs["comparison"] = "Dropper-compatible minus MCD43-own-QA usable mean"
    write_netcdf_atomic(result, args.output)
    args.map.parent.mkdir(parents=True, exist_ok=True)
    limit = float(np.quantile(np.abs(values), 0.98)) if values.size else 0.1
    projection = ccrs.PlateCarree()
    fig, axes = plt.subplots(4, 4, figsize=(16,15), subplot_kw={"projection":projection}, constrained_layout=True)
    extent=[float(result.lon.min()),float(result.lon.max()),float(result.lat.min()),float(result.lat.max())]
    mesh=None
    for veg_class,axis in enumerate(axes.flat,start=1):
        mesh=axis.pcolormesh(result.lon,result.lat,result.difference.sel(veg_class=veg_class),shading="nearest",cmap="coolwarm",vmin=-limit,vmax=limit,transform=projection)
        axis.coastlines(resolution="110m",linewidth=.4); axis.set_extent(extent,crs=projection); axis.set_title(f"VIC class {veg_class}")
    fig.colorbar(mesh,ax=axes,shrink=.55,label="albedo difference")
    fig.suptitle("Dropper-compatible minus MCD43-own-QA WSA albedo")
    fig.savefig(args.map,dpi=170); plt.close(fig)
    args.report.parent.mkdir(parents=True,exist_ok=True)
    tmp=args.report.with_suffix(args.report.suffix+".partial"); tmp.write_text(json.dumps(statistics,indent=2,sort_keys=True)+"\n"); tmp.replace(args.report)
    result.close(); print(json.dumps(statistics,sort_keys=True)); return 0


if __name__ == "__main__": raise SystemExit(main())
