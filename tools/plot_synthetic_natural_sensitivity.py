#!/usr/bin/env python3
"""Plot global and regional synthetic-counterfactual method diagnostics."""

import argparse
from pathlib import Path

import cartopy.crs as ccrs
import matplotlib.pyplot as plt
import numpy as np
from netCDF4 import Dataset


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--global-output", type=Path, required=True)
    parser.add_argument("--region-output", type=Path, required=True)
    args = parser.parse_args()
    if args.global_output.exists() or args.region_output.exists():
        raise FileExistsError("refusing to overwrite sensitivity figures")
    with Dataset(args.input) as source:
        lat = np.asarray(source["lat"][:]); lon = np.asarray(source["lon"][:])
        method = np.asarray(source["synthetic_counterfactual_method"][:])
    rows, cols = np.where(method > 0)
    colors = np.where(method[rows, cols] == 1, "#d68c45", "#a4161a")
    fig = plt.figure(figsize=(14, 6), constrained_layout=True)
    axis = fig.add_subplot(1, 1, 1, projection=ccrs.Robinson())
    axis.coastlines(linewidth=.4); axis.set_global()
    axis.scatter(lon[cols], lat[rows], s=1.2, c=colors, transform=ccrs.PlateCarree(), rasterized=True)
    axis.set_title("2015 synthetic-natural counterfactual cells (orange local; red nearest donor)")
    args.global_output.parent.mkdir(parents=True, exist_ok=True); fig.savefig(args.global_output, dpi=180); plt.close(fig)
    regions = (("South/East Asia", 65, 145, 5, 50), ("Sub-Saharan Africa", -20, 55, -35, 20), ("Europe/Central Asia", -15, 90, 30, 65), ("Americas", -125, -35, -45, 55))
    fig, axes = plt.subplots(2, 2, figsize=(14, 8), subplot_kw={"projection": ccrs.PlateCarree()}, constrained_layout=True)
    for axis, (title, west, east, south, north) in zip(axes.flat, regions):
        axis.coastlines(linewidth=.45); axis.set_extent((west, east, south, north)); axis.set_title(title)
        axis.scatter(lon[cols], lat[rows], s=2, c=colors, transform=ccrs.PlateCarree(), rasterized=True)
    args.region_output.parent.mkdir(parents=True, exist_ok=True); fig.savefig(args.region_output, dpi=180); plt.close(fig)


if __name__ == "__main__":
    main()
