#!/usr/bin/env python3
"""Derive and map linear fcanopy for class-conditioned NDVI QA products."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cartopy.crs as ccrs
import matplotlib.pyplot as plt
import numpy as np
import xarray as xr

from vic_parameter.netcdf import write_netcdf_atomic
from vic_parameter.vegetation import fcanopy_from_ndvi


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--map", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    for path in (args.output, args.map, args.report):
        if path.exists():
            raise FileExistsError(f"Refusing to overwrite: {path}")
    with xr.open_dataset(args.input) as source:
        result = fcanopy_from_ndvi(source["ndvi_usable"]).load()
        result.attrs.update(
            source_ndvi=str(args.input.resolve()),
            qa_tier="usable",
            class_mapping=source.attrs["class_mapping"],
        )
    valid = np.isfinite(result.fcanopy_unclipped.values)
    total = int(valid.sum())
    low = int(result.clipped_to_minimum.values.sum())
    high = int(result.clipped_to_maximum.values.sum())
    statistics = {
        "valid_class_cells": total,
        "clipped_to_minimum": low,
        "clipped_to_maximum": high,
        "fraction_clipped_to_minimum": low / total if total else None,
        "fraction_clipped_to_maximum": high / total if total else None,
        "fcanopy_mean": float(result.fcanopy.mean()),
    }
    write_netcdf_atomic(result, args.output)

    args.map.parent.mkdir(parents=True, exist_ok=True)
    projection = ccrs.PlateCarree()
    figure, axes = plt.subplots(4, 4, figsize=(16, 15), subplot_kw={"projection": projection}, constrained_layout=True)
    extent = [float(result.lon.min()), float(result.lon.max()), float(result.lat.min()), float(result.lat.max())]
    mesh = None
    for veg_class, axis in enumerate(axes.flat, start=1):
        data = result.fcanopy.sel(veg_class=veg_class)
        mesh = axis.pcolormesh(result.lon, result.lat, data, shading="nearest", cmap="YlGn", vmin=0, vmax=1, transform=projection)
        axis.coastlines(resolution="110m", linewidth=0.4)
        axis.set_extent(extent, crs=projection)
        axis.set_title(f"VIC class {veg_class}")
    figure.colorbar(mesh, ax=axes, shrink=0.55, label="linear fcanopy")
    figure.suptitle("Linear NDVI-derived fcanopy; usable QA")
    figure.savefig(args.map, dpi=170)
    plt.close(figure)

    args.report.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.report.with_suffix(args.report.suffix + ".partial")
    temporary.write_text(json.dumps(statistics, indent=2, sort_keys=True) + "\n")
    temporary.replace(args.report)
    result.close()
    print(json.dumps(statistics, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
