#!/usr/bin/env python3
"""Build sectoral groundwater fraction forcing from the WaterGAP Arc_ID tables."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

from vic_parameter.wateruse_gwfrac import arc_id_to_grid, fill_nearest, replicate_to_children

#: Relative layout of the WaterGAP tables inside the legacy forcing tree; the
#: tree root itself is a CLI argument so nothing is pinned to one user's paths.
SECTOR_TABLE_RELPATH = {
    "domestic": "domestic/input/G_FRACTGW_DOM.txt",
    "industrial": "historic/industrial/input/G_FRACTGW_MAN.txt",
    "irrigation": "irrigation/input/G_FRACTGW_IRRIG.txt",
}
LOOKUP_RELPATH = "historic/industrial/input/Arc_ID_lon_lat_continentalarea.txt"
DEFAULT_WATERGAP_ROOT = Path("/lustre/backup/WUR/ESG/marin052/waterUseForcing")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--sector", choices=sorted(SECTOR_TABLE_RELPATH) + ["livestock"], required=True)
    p.add_argument("--watergap-root", type=Path, default=DEFAULT_WATERGAP_ROOT,
                   help="root of the legacy forcing tree holding the WaterGAP Arc_ID tables")
    p.add_argument("--years", type=int, nargs="+", required=True)
    p.add_argument("--livestock-policy", choices=["zero", "domestic"], default="zero",
                   help="livestock has no WaterGAP table; 'zero' reproduces the legacy "
                        "assumption of 100%% surface water, 'domestic' borrows the domestic fraction")
    p.add_argument("--domain", type=Path,
                   default=Path("/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_domain_nogl.nc"))
    p.add_argument("--max-fill-steps", type=int, default=12)
    p.add_argument("--time-origin", type=int, default=1979)
    p.add_argument("--outdir", type=Path, default=Path("work/water_use/gwfrac"))
    args = p.parse_args()

    dom = xr.open_dataset(args.domain)
    lat, lon = dom["lat"].values, dom["lon"].values
    active = np.isfinite(dom["mask"].values)

    # 0.5-degree parent grid nested exactly inside the 5-arcmin domain
    plat = lat.reshape(-1, 6).mean(axis=1)
    plon = lon.reshape(-1, 6).mean(axis=1)
    parent_active = active.reshape(plat.size, 6, plon.size, 6).any(axis=(1, 3))

    source = args.sector if args.sector != "livestock" else args.livestock_policy
    if args.sector == "livestock" and args.livestock_policy == "zero":
        parent = np.zeros((plat.size, plon.size))
        report = {"note": "livestock set to zero groundwater fraction (legacy assumption)"}
    else:
        table = args.watergap_root / SECTOR_TABLE_RELPATH["domestic" if source == "domestic" else source]
        values = pd.read_csv(table, sep="\t")
        values.columns = [c.strip().strip('"') for c in values.columns]
        lookup = pd.read_csv(args.watergap_root / LOOKUP_RELPATH, sep="\t")
        parent = arc_id_to_grid(values, lookup, plat, plon)
        parent, report = fill_nearest(parent, parent_active, max_steps=args.max_fill_steps)
        report["source_table"] = str(table)

    # Cells the expansion could not reach (isolated islands, mostly) take the
    # sector's global mean rather than 0.0: a fraction of 0 asserts 100% surface
    # water, which is a claim, whereas the mean is the least-informative default.
    unreached = parent_active & ~np.isfinite(parent)
    if unreached.any():
        fallback = float(np.nanmean(parent[parent_active])) if np.isfinite(parent[parent_active]).any() else 0.0
        parent = np.where(unreached, fallback, parent)
        report["unreached_filled_with_global_mean"] = int(unreached.sum())
        report["global_mean_used"] = round(fallback, 5)
    parent = np.clip(np.where(np.isfinite(parent), parent, 0.0), 0.0, 1.0)
    child = np.where(active, replicate_to_children(parent), np.nan)

    valid = child[active]
    report.update({
        "sector": args.sector,
        "active_cells": int(active.sum()),
        "min": round(float(np.nanmin(valid)), 5),
        "mean": round(float(np.nanmean(valid)), 5),
        "max": round(float(np.nanmax(valid)), 5),
        "cells_at_zero_pct": round(100.0 * float((valid == 0).mean()), 3),
        "cells_at_one_pct": round(100.0 * float((valid == 1).mean()), 3),
        "outside_unit_interval": int(((valid < 0) | (valid > 1)).sum()),
        "years": [min(args.years), max(args.years)],
        "time_invariant": True,
    })
    print(json.dumps(report, indent=2), flush=True)

    outdir = args.outdir / args.sector
    outdir.mkdir(parents=True, exist_ok=True)
    for year in args.years:
        days = (np.datetime64(f"{year}-01-01") - np.datetime64(f"{args.time_origin}-01-01")).astype("timedelta64[D]").astype(int)
        ds = xr.Dataset({"groundwater_fraction": (("time", "lat", "lon"), child.astype(np.float32)[None, :, :])},
                        coords={"time": ("time", [float(days)]), "lat": lat, "lon": lon},
                        attrs={"title": f"{args.sector} groundwater fraction of water abstraction, {year}",
                               "source": report.get("source_table", "constant"),
                               "method": "WaterGAP 0.5 degree Arc_ID table replicated onto 5 arcmin; "
                                         "gaps filled by bounded nearest-neighbour expansion",
                               "time_invariant": "yes - the source carries no time dimension",
                               "summary": json.dumps(report)})
        ds["groundwater_fraction"].attrs.update(units="fraction", long_name=f"{args.sector} groundwater fraction")
        ds["time"].attrs.update(units=f"days since {args.time_origin}-01-01 00:00:00",
                                calendar="standard", standard_name="time", axis="T")
        ds["lat"].attrs.update(units="degrees_north", axis="Y")
        ds["lon"].attrs.update(units="degrees_east", axis="X")
        ds.to_netcdf(outdir / f"{args.sector}_gwfrac_5min_{year}.nc",
                     encoding={"groundwater_fraction": {"zlib": True, "complevel": 4, "_FillValue": -9999.0},
                               "time": {"dtype": "float64", "_FillValue": None}})
    qa = Path("qa/water_use"); qa.mkdir(parents=True, exist_ok=True)
    (qa / f"{args.sector}_gwfrac.json").write_text(json.dumps(report, indent=2))
    print(f"wrote {len(args.years)} files -> {outdir}", flush=True)


if __name__ == "__main__":
    main()
