#!/usr/bin/env python3
"""Plot agricultural-region views of unallocated Candidate-L crop."""

import argparse
from pathlib import Path

import cartopy.crs as ccrs
import matplotlib.pyplot as plt
import numpy as np
from netCDF4 import Dataset


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"refusing to overwrite {args.output}")
    with Dataset(args.input) as source:
        lat = np.asarray(source["lat"][::4]); lon = np.asarray(source["lon"][::4])
        field = np.asarray(source["unallocated_crop_fraction"][::4, ::4])
    regions = (("South/East Asia", 65, 145, 5, 50), ("Sub-Saharan Africa", -20, 55, -35, 20), ("Europe/Central Asia", -15, 90, 30, 65), ("Americas", -125, -35, -45, 55))
    positive = field[field > 0]
    vmax = np.nanpercentile(positive, 99)
    fig, axes = plt.subplots(2, 2, figsize=(14, 8), subplot_kw={"projection": ccrs.PlateCarree()}, constrained_layout=True)
    for axis, (title, west, east, south, north) in zip(axes.flat, regions):
        image = axis.pcolormesh(lon, lat, np.ma.masked_less_equal(field, 0), transform=ccrs.PlateCarree(), cmap="YlOrRd", vmin=0, vmax=vmax)
        axis.set_extent((west, east, south, north)); axis.coastlines(linewidth=.45); axis.set_title(title)
        fig.colorbar(image, ax=axis, shrink=.7, label="unallocated crop fraction")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.output, dpi=180)
    plt.close(fig)


if __name__ == "__main__":
    main()
