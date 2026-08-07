#!/usr/bin/env python3
"""Accept and plot annual v2 crop-management split diagnostics."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cartopy.crs as ccrs
import matplotlib.pyplot as plt
import numpy as np
from netCDF4 import Dataset


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--summary-root", type=Path, required=True)
    parser.add_argument("--annual-root", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--timeseries", type=Path, required=True)
    parser.add_argument("--map", type=Path, required=True)
    parser.add_argument("--region-map", type=Path, required=True)
    args = parser.parse_args()
    records = [json.loads((args.summary_root / f"annual_{year}.json").read_text()) for year in range(2003, 2023)]
    if max(record["maximum_crop_split_closure_error"] for record in records) > 2e-7:
        raise ValueError("crop split closure QA failed")
    report = {
        "status": "passed_audit_split_with_unallocated_crop_pending_fallback_decision",
        "paddy_policy": "min(raw monthly paddy, official MMCAG max_ir)",
        "records": records,
    }
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    args.manifest.write_text(json.dumps(report, indent=2) + "\n")
    years = [r["year"] for r in records]
    fig, ax = plt.subplots(figsize=(10, 5), constrained_layout=True)
    for key, label, color in (("rainfed", "Rainfed", "#628b48"), ("irrigated_non_paddy", "Irrigated non-paddy", "#d39b3a"), ("irrigated_paddy", "Irrigated paddy", "#287c8e"), ("unallocated", "No MIRCA support", "#b23a48")):
        ax.plot(years, [r["areas_mha"][key] for r in records], marker="o", label=label, color=color)
    ax.set(xlabel="Year", ylabel="Area (Mha)", title="Candidate-L v2 crop management split")
    ax.grid(alpha=.2); ax.legend(frameon=False, ncol=2)
    args.timeseries.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.timeseries, dpi=180); plt.close(fig)

    path = args.annual_root / "MIRCA-OS_v2_candidate_L_crop_split_2015_5min_domain_nogl.nc"
    with Dataset(path) as source:
        lat = np.asarray(source["lat"][:]); lon = np.asarray(source["lon"][:])
        fields = list(np.asarray(source["crop_fraction"][:])) + [np.asarray(source["unallocated_crop_fraction"][:])]
    titles = ("Rainfed", "Irrigated non-paddy", "Irrigated paddy", "No MIRCA support")
    fig, axes = plt.subplots(2, 2, figsize=(15, 8), subplot_kw={"projection": ccrs.Robinson()}, constrained_layout=True)
    for axis, field, title in zip(axes.flat, fields, titles):
        image = axis.pcolormesh(lon, lat, np.ma.masked_less_equal(field, 0), transform=ccrs.PlateCarree(), cmap="YlGnBu", vmin=0, vmax=np.nanpercentile(field[field > 0], 99))
        axis.coastlines(linewidth=.35); axis.set_global(); axis.set_title(title)
        fig.colorbar(image, ax=axis, shrink=.7, label="fraction of grid cell")
    args.map.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.map, dpi=180); plt.close(fig)
    regions = (("South/East Asia", 65, 145, 5, 50), ("Sub-Saharan Africa", -20, 55, -35, 20), ("Europe/Central Asia", -15, 90, 30, 65), ("Americas", -125, -35, -45, 55))
    field = fields[-1]
    vmax = np.nanpercentile(field[field > 0], 99)
    fig, axes = plt.subplots(2, 2, figsize=(14, 8), subplot_kw={"projection": ccrs.PlateCarree()}, constrained_layout=True)
    for axis, (title, west, east, south, north) in zip(axes.flat, regions):
        image = axis.pcolormesh(lon, lat, np.ma.masked_less_equal(field, 0), transform=ccrs.PlateCarree(), cmap="YlOrRd", vmin=0, vmax=vmax)
        axis.set_extent((west, east, south, north)); axis.coastlines(linewidth=.45); axis.set_title(title)
        fig.colorbar(image, ax=axis, shrink=.7, label="unallocated crop fraction")
    args.region_map.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.region_map, dpi=180); plt.close(fig)
    print(f"wrote {args.manifest}, {args.timeseries}, {args.map}, and {args.region_map}")


if __name__ == "__main__":
    main()
