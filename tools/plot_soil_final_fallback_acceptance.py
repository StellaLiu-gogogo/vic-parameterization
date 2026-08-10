#!/usr/bin/env python3
"""Aggregate final soil fallback provenance and draw acceptance maps."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

import cartopy.crs as ccrs
from matplotlib.colors import BoundaryNorm, ListedColormap
import matplotlib.pyplot as plt
import numpy as np
import xarray as xr


LABELS = (
    "inactive", "SoilGrids2", "FAO/WISE direct", "FAO/WISE nearest",
    "Nijssen parent", "climate-band default",
)
COLORS = ("#e8e5dd", "#22577a", "#4f9d69", "#e9c46a", "#e76f51", "#7b2cbf")


def atomic_json(payload: dict[str, object], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".partial")
    temporary.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    os.replace(temporary, path)


def draw_map(ax, lon, lat, values, title, extent=None):
    cmap = ListedColormap(COLORS)
    norm = BoundaryNorm(np.arange(-0.5, 6.5), cmap.N)
    mesh = ax.pcolormesh(lon, lat, values, cmap=cmap, norm=norm, shading="nearest", transform=ccrs.PlateCarree())
    ax.set_extent(extent or [-180, 180, -56, 84], crs=ccrs.PlateCarree())
    ax.coastlines(linewidth=0.35, color="#333333")
    ax.set_title(title, fontsize=10)
    return mesh


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", type=Path)
    parser.add_argument("tile_root", type=Path)
    parser.add_argument("output_dir", type=Path)
    args = parser.parse_args()
    layout = json.loads(args.manifest.read_text())
    ny, nx = layout["domain_shape"]["lat"], layout["domain_shape"]["lon"]
    flags = np.zeros((3, ny, nx), dtype=np.uint8)
    counts = np.zeros((3, 6), dtype=np.int64)
    for tile in layout["tiles"]:
        ys = slice(tile["row_start"], tile["row_stop"])
        xs = slice(tile["column_start"], tile["column_stop"])
        path = args.tile_root / f"{tile['tile_id']}.nc"
        with xr.open_dataset(path, engine="netcdf4") as dataset:
            tile_flags = np.asarray(dataset["soil_parameter_source_flag"], dtype=np.uint8)
        flags[:, ys, xs] = tile_flags
        for layer in range(3):
            counts[layer] += np.bincount(tile_flags[layer].ravel(), minlength=6)[:6]

    domain_path = Path(layout["domain"])
    with xr.open_dataset(domain_path, engine="netcdf4") as domain:
        lat = np.asarray(domain.lat)
        lon = np.asarray(domain.lon)
        active = np.asarray(domain["mask"]) > 0
    worst = flags.max(axis=0)
    worst[~active] = 0
    fallback_only = np.where(worst >= 4, worst, 0).astype(np.uint8)
    unresolved = int(np.count_nonzero(active[None] & (flags == 0)))
    fallback_cells = {LABELS[value]: int(np.count_nonzero(worst == value)) for value in (4, 5)}
    payload = {
        "schema_version": 1,
        "tile_count": len(layout["tiles"]),
        "active_cell_count": int(active.sum()),
        "unresolved_active_layer_cells": unresolved,
        "source_layer_counts": {
            f"layer_{layer + 1}": {LABELS[value]: int(counts[layer, value]) for value in range(6)}
            for layer in range(3)
        },
        "worst_source_cell_counts": fallback_cells,
        "inputs": {"manifest": str(args.manifest.resolve()), "tile_root": str(args.tile_root.resolve())},
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    atomic_json(payload, args.output_dir / "soil_final_fallback_global_summary.json")

    projection = ccrs.Robinson()
    fig = plt.figure(figsize=(15, 8.5), constrained_layout=True)
    ax = fig.add_subplot(1, 1, 1, projection=projection)
    mesh = draw_map(ax, lon, lat, worst, "Final 5' soil hydraulic parameter provenance (worst source across 3 layers)")
    colorbar = fig.colorbar(mesh, ax=ax, orientation="horizontal", pad=0.04, shrink=0.86, ticks=range(6))
    colorbar.ax.set_xticklabels(LABELS, rotation=20, ha="right")
    fig.savefig(args.output_dir / "global_soil_source_provenance.png", dpi=220)
    plt.close(fig)

    regions = (
        ("Global fallback locations", [-180, 180, -56, 84]),
        ("Arctic islands", [-180, 180, 58, 84]),
        ("Caribbean and Central America", [-100, -55, 5, 30]),
        ("Maritime Southeast Asia", [90, 180, -15, 25]),
    )
    fig, axes = plt.subplots(2, 2, figsize=(16, 10), subplot_kw={"projection": ccrs.PlateCarree()}, constrained_layout=True)
    for ax, (title, extent) in zip(axes.ravel(), regions):
        mesh = draw_map(ax, lon, lat, fallback_only, title, extent)
    colorbar = fig.colorbar(mesh, ax=axes.ravel().tolist(), orientation="horizontal", pad=0.04, shrink=0.7, ticks=range(6))
    colorbar.ax.set_xticklabels(LABELS, rotation=20, ha="right")
    fig.savefig(args.output_dir / "historical_and_default_fallback_regions.png", dpi=220)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(11, 5), constrained_layout=True)
    for value, color in ((4, COLORS[4]), (5, COLORS[5])):
        lat_counts = np.count_nonzero(worst == value, axis=1)
        ax.plot(lat, lat_counts, color=color, linewidth=1.4, label=f"{LABELS[value]} ({fallback_cells[LABELS[value]]:,} cells)")
    ax.set(xlabel="Latitude", ylabel="5' cells per latitude row", title="Latitude distribution of final soil fallback cells", xlim=(-56, 84))
    ax.grid(alpha=0.25)
    ax.legend(frameon=False)
    fig.savefig(args.output_dir / "fallback_latitude_distribution.png", dpi=220)
    plt.close(fig)


if __name__ == "__main__":
    main()
