#!/usr/bin/env python3
"""Create polar, seam, and extreme-value supplemental albedo QA figures."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

import cartopy.crs as ccrs
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import netCDF4
import numpy as np


def read(variable, key):
    return np.ma.asarray(variable[key]).astype("float32").filled(np.nan)


def save(fig, path, inventory):
    if path.exists():
        raise FileExistsError(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".partial")
    fig.savefig(temporary, dpi=200, bbox_inches="tight", format="png")
    plt.close(fig); os.replace(temporary, path); inventory.append(str(path.resolve()))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--static", type=Path, required=True)
    parser.add_argument("--diagnostic", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--inventory", type=Path, required=True)
    args = parser.parse_args()
    if args.inventory.exists():
        raise FileExistsError(args.inventory)
    inventory = []
    with netCDF4.Dataset(args.static) as root:
        lon = read(root["lon"], slice(None, None, 4)); lat = read(root["lat"], slice(None, None, 4))
        # Class 14 exposes the winter fallback and dryland extremes most clearly.
        barren = read(root["albedo"], (slice(None), 13, slice(None, None, 4), slice(None, None, 4)))
    fig, axes = plt.subplots(1, 3, figsize=(15, 5), subplot_kw={"projection": ccrs.NorthPolarStereo()}, constrained_layout=True)
    for axis, month in zip(axes, (0, 3, 11)):
        mesh = axis.pcolormesh(lon, lat, barren[month], transform=ccrs.PlateCarree(), cmap="cividis", vmin=0, vmax=0.8, rasterized=True)
        axis.set_extent((-180, 180, 55, 90), ccrs.PlateCarree()); axis.coastlines(linewidth=0.4)
        axis.set_title(("JAN", "APR", "DEC")[(0, 3, 11).index(month)])
    fig.colorbar(mesh, ax=axes, label="Class-14 MODIS-observed albedo")
    fig.suptitle("High-latitude barren albedo | polar projection | selected primary candidate")
    save(fig, args.output_dir / "albedo-wsa_VIC14_MODIS-barren_static_2003-2022_polar-high-latitude_months-01-04-12.png", inventory)

    fig, axes = plt.subplots(2, 2, figsize=(13, 8), subplot_kw={"projection": ccrs.PlateCarree()}, constrained_layout=True)
    for axis, (month, extent, label) in zip(axes.flat, ((0, (150, 180, -30, 70), "west JAN"),
                                                        (0, (-180, -150, -30, 70), "east JAN"),
                                                        (6, (150, 180, -30, 70), "west JUL"),
                                                        (6, (-180, -150, -30, 70), "east JUL"))):
        mesh = axis.pcolormesh(lon, lat, barren[month], transform=ccrs.PlateCarree(), cmap="cividis", vmin=0, vmax=0.8, rasterized=True)
        axis.set_extent(extent, ccrs.PlateCarree()); axis.coastlines(linewidth=0.4); axis.set_title(label)
    fig.colorbar(mesh, ax=axes, label="Class-14 albedo")
    fig.suptitle("Date-line continuity check | class 14 | January and July")
    save(fig, args.output_dir / "albedo-wsa_VIC14_MODIS-barren_static_2003-2022_dateline-continuity_months-01-07.png", inventory)

    with netCDF4.Dataset(args.diagnostic) as root:
        observed = read(root["modis_observed_barren_dynamic_mean"], (slice(None), slice(None, None, 4), slice(None, None, 4)))
    fig, axes = plt.subplots(2, 3, figsize=(15, 8), subplot_kw={"projection": ccrs.PlateCarree()}, constrained_layout=True)
    regions = ((-20, 40, 10, 35, "Sahara"), (35, 60, 12, 33, "Arabia"), (45, 100, 30, 55, "Central Asia"))
    for row, month in enumerate((0, 6)):
        for column, (*extent, label) in enumerate(regions):
            axis = axes[row, column]
            mesh = axis.pcolormesh(lon, lat, observed[month], transform=ccrs.PlateCarree(), cmap="cividis", vmin=0, vmax=0.8, rasterized=True)
            axis.set_extent(extent, ccrs.PlateCarree()); axis.coastlines(linewidth=0.4); axis.set_title(f"{label} {'JAN' if month == 0 else 'JUL'}")
    fig.colorbar(mesh, ax=axes, label="Dynamic-mean class-14 albedo")
    fig.suptitle("Dryland and extreme-value spatial check | MODIS-observed barren")
    save(fig, args.output_dir / "albedo-wsa_VIC14_MODIS-barren_dynamic-mean_2003-2022_dryland-extremes_months-01-07.png", inventory)

    payload = {"status": "supplemental_acceptance_figures", "figure_count": len(inventory), "figures": inventory}
    args.inventory.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.inventory.with_suffix(args.inventory.suffix + ".partial")
    temporary.write_text(json.dumps(payload, indent=2) + "\n"); os.replace(temporary, args.inventory)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
