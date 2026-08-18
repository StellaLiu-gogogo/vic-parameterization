#!/usr/bin/env python3
"""Plot and summarize Version-A Cv16 domain reconciliation provenance."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cartopy.crs as ccrs
import matplotlib.pyplot as plt
import netCDF4
import numpy as np
from matplotlib.colors import BoundaryNorm, ListedColormap


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pattern", required=True)
    parser.add_argument("--figure", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    if args.figure.exists() or args.report.exists():
        raise FileExistsError("refusing to overwrite reconciliation audit")
    years = range(2003, 2023)
    annual = []
    far_union = None
    with netCDF4.Dataset(Path(args.pattern.format(year=2003))) as source:
        lat = np.asarray(source["lat"][:]); lon = np.asarray(source["lon"][:])
    for year in years:
        with netCDF4.Dataset(Path(args.pattern.format(year=year))) as source:
            flag = np.ma.filled(source["domain_reconciliation_flag"][:], 255)
            distance = np.ma.filled(source["natural_donor_distance_km"][:], np.nan)
        far = flag == 3
        far_union = far.copy() if far_union is None else far_union | far
        annual.append({
            "year": year,
            "same_cell_multiyear_cells": int(np.sum(flag == 1)),
            "nearest_le_500km_cells": int(np.sum(flag == 2)),
            "nearest_gt_500km_cells": int(far.sum()),
            "maximum_distance_km": float(np.nanmax(distance)),
        })
    with netCDF4.Dataset(Path(args.pattern.format(year=2003))) as source:
        flag = np.ma.filled(source["domain_reconciliation_flag"][:], 255)
        distance = np.ma.filled(source["natural_donor_distance_km"][:], np.nan)
        cv = np.ma.filled(source["Cv"][:], np.nan)
    far_records = []
    for y, x in zip(*np.nonzero(far_union), strict=True):
        far_records.append({
            "lat": float(lat[y]), "lon": float(lon[x]),
            "distance_km_2003": float(distance[y, x]),
            "dominant_class_2003": int(np.nanargmax(cv[:, y, x]) + 1),
            "dominant_fraction_2003": float(np.nanmax(cv[:, y, x])),
        })

    args.figure.parent.mkdir(parents=True, exist_ok=True)
    fig = plt.figure(figsize=(15, 11))
    cmap = ListedColormap(["#e9c46a", "#2a9d8f", "#d1495b"])
    norm = BoundaryNorm([0.5, 1.5, 2.5, 3.5], cmap.N)
    axes = [
        fig.add_subplot(2, 1, 1, projection=ccrs.Robinson()),
        fig.add_subplot(2, 1, 2, projection=ccrs.PlateCarree()),
    ]
    field = np.where((flag >= 1) & (flag <= 3), flag, np.nan)
    for ax in axes:
        mesh = ax.pcolormesh(lon, lat, field, transform=ccrs.PlateCarree(), cmap=cmap, norm=norm, rasterized=True)
        ax.coastlines(linewidth=0.45)
    axes[0].set_global(); axes[0].set_title("Version-A domain reconciliation provenance, 2003")
    axes[1].set_extent([125, 160, 15, 30], crs=ccrs.PlateCarree())
    axes[1].set_title("Northwest Pacific cells with donor distance >500 km")
    axes[1].scatter([r["lon"] for r in far_records], [r["lat"] for r in far_records], marker="x", s=50, color="black", transform=ccrs.PlateCarree())
    colorbar = fig.colorbar(mesh, ax=axes, orientation="horizontal", pad=0.04, ticks=[1, 2, 3])
    colorbar.ax.set_xticklabels(["same-cell multiyear", "nearest <=500 km", "nearest >500 km"])
    fig.savefig(args.figure, dpi=180, bbox_inches="tight"); plt.close(fig)

    payload = {
        "schema_version": 1,
        "status": "technical_QA_pass_scientific_review_required_for_four_remote_island_cells",
        "annual": annual,
        "nearest_gt_500km_union_cells": len(far_records),
        "nearest_gt_500km_cells": far_records,
        "figure": str(args.figure.resolve()),
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
