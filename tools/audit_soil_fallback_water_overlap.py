#!/usr/bin/env python3
"""Audit final soil fallback cells against an independent MODIS water fraction."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

import cartopy.crs as ccrs
import matplotlib.pyplot as plt
import numpy as np
import xarray as xr


def summarize(water: np.ndarray) -> dict[str, object]:
    finite = water[np.isfinite(water)]
    return {
        "count": int(finite.size),
        "water_fraction_percentiles": {
            str(q): float(np.percentile(finite, q)) for q in (0, 25, 50, 75, 90, 95, 99, 100)
        },
        "count_water_fraction_ge_0.1": int(np.count_nonzero(finite >= 0.1)),
        "count_water_fraction_ge_0.5": int(np.count_nonzero(finite >= 0.5)),
        "count_water_fraction_ge_0.9": int(np.count_nonzero(finite >= 0.9)),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", type=Path)
    parser.add_argument("tile_root", type=Path)
    parser.add_argument("land_cover", type=Path)
    parser.add_argument("output_dir", type=Path)
    args = parser.parse_args()
    layout = json.loads(args.manifest.read_text())
    ny, nx = layout["domain_shape"]["lat"], layout["domain_shape"]["lon"]
    worst = np.zeros((ny, nx), dtype=np.uint8)
    for tile in layout["tiles"]:
        ys = slice(tile["row_start"], tile["row_stop"])
        xs = slice(tile["column_start"], tile["column_stop"])
        with xr.open_dataset(args.tile_root / f"{tile['tile_id']}.nc") as dataset:
            worst[ys, xs] = np.asarray(dataset.soil_parameter_source_flag).max(axis=0)
    with xr.open_dataset(args.land_cover, engine="netcdf4") as land_cover:
        water = np.asarray(land_cover.class_fraction.sel(land_cover_class=0))
        lat = np.asarray(land_cover.lat)
        lon = np.asarray(land_cover.lon)
    payload = {
        "schema_version": 1,
        "water_definition": "MCD12Q1 LC_Type2 raw class 0 fraction, year 2003",
        "limitations": "MODIS water overlap does not identify sub-pixel narrow rivers or distinguish lakes from ocean",
        "by_fallback_source": {
            "historical_nijssen_same_parent": summarize(water[worst == 4]),
            "climate_band_island_coastal_default": summarize(water[worst == 5]),
            "either_final_fallback": summarize(water[worst >= 4]),
        },
        "inputs": {
            "manifest": str(args.manifest.resolve()),
            "tile_root": str(args.tile_root.resolve()),
            "land_cover": str(args.land_cover.resolve()),
        },
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    output = args.output_dir / "soil_fallback_modis_water_overlap.json"
    temporary = output.with_suffix(".json.partial")
    temporary.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    os.replace(temporary, output)

    fallback_water = np.where(worst >= 4, water, np.nan)
    fig, axes = plt.subplots(2, 1, figsize=(15, 9), subplot_kw={"projection": ccrs.PlateCarree()}, constrained_layout=True)
    for ax, extent, title in (
        (axes[0], [-180, 180, -56, 84], "MODIS water fraction at final soil fallback cells"),
        (axes[1], [-180, 180, 55, 84], "High-latitude detail"),
    ):
        mesh = ax.pcolormesh(lon, lat, fallback_water, vmin=0, vmax=1, cmap="Blues", shading="nearest", transform=ccrs.PlateCarree())
        ax.set_extent(extent, crs=ccrs.PlateCarree())
        ax.coastlines(linewidth=0.35, color="#333333")
        ax.set_title(title)
    fig.colorbar(mesh, ax=axes, orientation="horizontal", label="MCD12Q1 LC_Type2 class-0 water fraction", shrink=0.7)
    fig.savefig(args.output_dir / "soil_fallback_modis_water_overlap.png", dpi=220)
    plt.close(fig)


if __name__ == "__main__":
    main()
