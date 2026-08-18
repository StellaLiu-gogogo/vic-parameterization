#!/usr/bin/env python3
"""Aggregate the Tessler (2015) 2.5' delta map to the official 5' domain."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import netCDF4
import numpy as np
import rasterio
import xarray as xr

from vic_parameter.wateruse_delta import clip_to_domain, tessler_to_5min


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--tessler", type=Path,
                   default=Path("/lustre/backup/WUR/ESG/dropp001/Data/Primary/Tessler2015/global_map_2.5min.tiff"))
    p.add_argument("--domain", type=Path,
                   default=Path("/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_domain_nogl.nc"))
    p.add_argument("--out", type=Path, default=Path("work/water_use/delta/delta_5min_nogl.nc"))
    p.add_argument("--compare", type=Path,
                   default=Path("/lustre/nobackup/WUR/ESG/liu297/vic_global/00pre_analysis/downscaling5min/03Routing/ForWaterUse/saves/delta_5min_global.nc"))
    args = p.parse_args()

    with rasterio.open(args.tessler) as src:
        raw = src.read(1)
        top, res = src.bounds.top, src.res[1]
    print(f"Tessler raw {raw.shape}, nodata {src.nodata}", flush=True)

    delta_global = tessler_to_5min(raw)
    src_lat = top - (np.arange(delta_global.shape[0]) + 0.5) * (res * 2)

    dom = xr.open_dataset(args.domain)
    target_lat = dom["lat"].values
    ascending = target_lat[0] < target_lat[-1]
    delta = clip_to_domain(delta_global, src_lat, target_lat[::-1] if ascending else target_lat)
    if ascending:
        delta = delta[::-1, :]

    mask = np.isfinite(dom["mask"].values)
    outside = (delta > 0) & ~mask
    delta = np.where(mask, delta, -1).astype(np.int32)

    summary = {
        "delta_cells": int((delta > 0).sum()),
        "delta_ids": int(np.unique(delta[delta > 0]).size),
        "delta_cells_outside_active_domain": int(outside.sum()),
    }

    if args.compare and args.compare.exists():
        ref = xr.open_dataset(args.compare)
        ref_v = ref[list(ref.data_vars)[0]].values
        ref_bin = np.isfinite(ref_v) & (ref_v > 0)
        new_bin = delta > 0
        summary["legacy_comparison"] = {
            "file": str(args.compare),
            "legacy_cells": int(ref_bin.sum()),
            "new_cells": int(new_bin.sum()),
            "cells_only_in_legacy": int((ref_bin & ~new_bin).sum()),
            "cells_only_in_new": int((new_bin & ~ref_bin).sum()),
            "identical_ids_where_both_present": bool(
                np.array_equal(ref_v[ref_bin & new_bin].astype(np.int32), delta[ref_bin & new_bin])
            ),
        }
    print(json.dumps(summary, indent=2), flush=True)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with netCDF4.Dataset(args.out, "w", format="NETCDF4") as ds:
        ds.createDimension("lat", target_lat.size)
        ds.createDimension("lon", dom["lon"].size)
        v = ds.createVariable("lat", "f8", ("lat",)); v.units = "degrees_north"; v[:] = target_lat
        v = ds.createVariable("lon", "f8", ("lon",)); v.units = "degrees_east"; v[:] = dom["lon"].values
        v = ds.createVariable("delta", "i4", ("lat", "lon"), zlib=True, complevel=4, fill_value=np.int32(-1))
        v.units = "1"
        v.long_name = "Tessler (2015) delta identifier aggregated to 5 arc-minute"
        v.comment = "Majority rule; blocks with more than 50% no-data are fill. 0 in the source is no-data."
        v[:] = delta
        ds.title = "Tessler 2015 delta map on the VIC global 5 arc-minute no-Greenland domain"
        ds.Conventions = "CF-1.8"
        ds.source = str(args.tessler)
        ds.summary = json.dumps(summary)
    print(f"wrote {args.out}", flush=True)


if __name__ == "__main__":
    main()
