#!/usr/bin/env python3
"""Plot native sink classes globally and in selected diagnostic regions."""

from __future__ import annotations

import argparse
from pathlib import Path

import cartopy.crs as ccrs
import matplotlib.pyplot as plt
import pandas as pd


REGIONS = {
    "amazon_mouth": (-56, -46, -5, 4),
    "mississippi_delta": (-95, -87, 26, 33),
    "nile_and_sahara": (20, 40, 15, 32),
    "central_asia": (45, 90, 30, 55),
}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-csv", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    data = pd.read_csv(args.input_csv)
    data["class"] = "inland >10 native pixels from nodata"
    data.loc[data.native_nodata_chebyshev_px_le10 >= 0, "class"] = (
        "within 10 native pixels of nodata"
    )
    data.loc[data.also_strict_sink == 1, "class"] = "also strict outlet"
    colors = {
        "within 10 native pixels of nodata": "#2b8cbe",
        "inland >10 native pixels from nodata": "#d7301f",
        "also strict outlet": "#54278f",
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    extents = {"global": (-180, 180, -56, 84), **REGIONS}
    for name, extent in extents.items():
        west, east, south, north = extent
        selected = data[
            data.lon.between(west, east) & data.lat.between(south, north)
        ]
        figure = plt.figure(figsize=(13, 6.5))
        axis = figure.add_subplot(1, 1, 1, projection=ccrs.PlateCarree())
        axis.set_extent(extent, crs=ccrs.PlateCarree())
        axis.coastlines(resolution="110m", linewidth=0.5)
        for label, color in colors.items():
            subset = selected[selected["class"] == label]
            axis.scatter(
                subset.lon,
                subset.lat,
                s=2 if name == "global" else 8,
                color=color,
                alpha=0.55,
                transform=ccrs.PlateCarree(),
                label=f"{label} (n={len(subset):,})",
            )
        axis.legend(loc="lower left", fontsize=7, markerscale=2)
        axis.set_title(f"HydroSHEDS 30″ maximum-ACC anchor sinks: {name}")
        figure.savefig(
            args.output_dir / f"routing_mainstem_sinks_{name}.png",
            dpi=180,
            bbox_inches="tight",
        )
        plt.close(figure)


if __name__ == "__main__":
    main()
