#!/usr/bin/env python3
"""Independent global QA and maps for soil depth/baseflow candidate v4."""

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


VARIABLES = ("Ds", "Dsmax", "Ws", "c")


def stats(values: np.ndarray) -> dict[str, object]:
    finite = values[np.isfinite(values)]
    return {
        "count": int(finite.size),
        "missing": int(values.size - finite.size),
        "percentiles": {str(q): float(np.percentile(finite, q)) for q in (0, 1, 5, 25, 50, 75, 95, 99, 100)},
    }


def map_panel(ax, lon, lat, values, title, cmap="viridis", vmin=None, vmax=None):
    mesh = ax.pcolormesh(lon, lat, values, shading="nearest", cmap=cmap, vmin=vmin, vmax=vmax, transform=ccrs.PlateCarree())
    ax.set_extent([-180, 180, -56, 84], crs=ccrs.PlateCarree())
    ax.coastlines(linewidth=0.3, color="#333333")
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
    with xr.open_dataset(layout["domain"], engine="netcdf4") as domain:
        lat, lon = np.asarray(domain.lat), np.asarray(domain.lon)
        canonical_active = np.asarray(domain["mask"]) > 0
    depth = np.full((3, ny, nx), np.nan, dtype=np.float32)
    porosity3 = np.full((ny, nx), np.nan, dtype=np.float32)
    source = np.zeros((ny, nx), dtype=np.uint8)
    distance = np.full((ny, nx), np.nan, dtype=np.float32)
    baseflow = {name: np.full((ny, nx), np.nan, dtype=np.float32) for name in VARIABLES}
    for tile in layout["tiles"]:
        ys = slice(tile["row_start"], tile["row_stop"])
        xs = slice(tile["column_start"], tile["column_stop"])
        with xr.open_dataset(args.tile_root / f"{tile['tile_id']}.nc", engine="netcdf4") as dataset:
            depth[:, ys, xs] = np.asarray(dataset.soil_depth, dtype=np.float32)
            porosity3[ys, xs] = np.asarray(dataset.porosity.isel(depth=2), dtype=np.float32)
            source[ys, xs] = np.asarray(dataset.soil_depth_source_class, dtype=np.uint8)
            distance[ys, xs] = np.asarray(dataset.soil_depth_nearest_distance_km, dtype=np.float32)
            for name in VARIABLES:
                baseflow[name][ys, xs] = np.asarray(dataset[name], dtype=np.float32)
    candidate_active = source > 0
    active = canonical_active
    closure = depth[2] * porosity3 * 1000.0 - 100.0
    payload = {
        "schema_version": 1,
        "tile_count": len(layout["tiles"]),
        "canonical_active_cell_count": int(active.sum()),
        "candidate_active_cell_count": int(candidate_active.sum()),
        "canonical_active_unassigned_count": int(np.count_nonzero(active & ~candidate_active)),
        "candidate_active_outside_canonical_count": int(np.count_nonzero(candidate_active & ~active)),
        "soil_depth_source_counts": {
            "historical_parent": int(np.count_nonzero(active & (source == 1))),
            "historical_nearest": int(np.count_nonzero(active & (source == 2))),
            "uncalibrated_prior": int(np.count_nonzero(active & (source == 3))),
        },
        "outside_canonical_source_counts": {
            "historical_parent": int(np.count_nonzero(~active & (source == 1))),
            "historical_nearest": int(np.count_nonzero(~active & (source == 2))),
            "uncalibrated_prior": int(np.count_nonzero(~active & (source == 3))),
        },
        "soil_depth_m": {f"layer_{i + 1}": stats(depth[i][active]) for i in range(3)},
        "total_soil_depth_m": stats(depth[:, active].sum(axis=0)),
        "nearest_distance_km": stats(distance[active & (source == 2)]),
        "bottom_storage_closure_mm": {
            "maximum_absolute_error": float(np.nanmax(np.abs(closure[active]))),
            "mean_error": float(np.nanmean(closure[active])),
        },
        "baseflow": {name: stats(values[active]) for name, values in baseflow.items()},
        "baseflow_runtime_used_when_GWM_true": False,
        "input": str(args.tile_root.resolve()),
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    output = args.output_dir / "soil_depth_baseflow_v4_global_qa.json"
    temporary = output.with_suffix(".json.partial")
    temporary.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    os.replace(temporary, output)

    masked_depth = np.where(active[None], depth, np.nan)
    fig, axes = plt.subplots(2, 2, figsize=(16, 9), subplot_kw={"projection": ccrs.Robinson()}, constrained_layout=True)
    fields = (*masked_depth, np.where(active, masked_depth.sum(axis=0), np.nan))
    titles = ("Layer 1 effective depth", "Layer 2 effective depth", "Layer 3: 100 mm / porosity", "Total model-effective depth")
    limits = ((0.25, 0.35), (0.0, 3.0), (0.15, 0.35), (0.5, 3.5))
    for ax, field, title, (vmin, vmax) in zip(axes.ravel(), fields, titles, limits):
        mesh = map_panel(ax, lon, lat, field, title, vmin=vmin, vmax=vmax)
        fig.colorbar(mesh, ax=ax, orientation="horizontal", pad=0.03, label="m", shrink=0.82)
    fig.savefig(args.output_dir / "global_effective_soil_depth.png", dpi=220)
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(16, 5.5), subplot_kw={"projection": ccrs.Robinson()}, constrained_layout=True)
    cmap = ListedColormap(("#e8e5dd", "#22577a", "#e9c46a", "#e76f51"))
    norm = BoundaryNorm(np.arange(-0.5, 4.5), cmap.N)
    mesh = axes[0].pcolormesh(lon, lat, source, cmap=cmap, norm=norm, shading="nearest", transform=ccrs.PlateCarree())
    axes[0].set_global(); axes[0].coastlines(linewidth=0.3); axes[0].set_title("Effective depth source")
    cb = fig.colorbar(mesh, ax=axes[0], orientation="horizontal", ticks=range(4), pad=0.03)
    cb.ax.set_xticklabels(("inactive", "parent", "nearest <=150 km", "prior"), rotation=15)
    distance_map = np.where(source == 2, distance, np.nan)
    mesh = map_panel(axes[1], lon, lat, distance_map, "Historical nearest-source distance", cmap="magma", vmin=0, vmax=150)
    fig.colorbar(mesh, ax=axes[1], orientation="horizontal", pad=0.03, label="km")
    fig.savefig(args.output_dir / "global_effective_depth_source_and_distance.png", dpi=220)
    plt.close(fig)

    mismatch = np.zeros((ny, nx), dtype=np.int8)
    mismatch[active & ~candidate_active] = 1
    mismatch[candidate_active & ~active] = 2
    fig, ax = plt.subplots(figsize=(15, 6), subplot_kw={"projection": ccrs.Robinson()}, constrained_layout=True)
    mismatch_cmap = ListedColormap(("#e8e5dd", "#e9c46a", "#d62828"))
    mismatch_norm = BoundaryNorm(np.arange(-0.5, 3.5), mismatch_cmap.N)
    mesh = ax.pcolormesh(lon, lat, mismatch, cmap=mismatch_cmap, norm=mismatch_norm, shading="nearest", transform=ccrs.PlateCarree())
    ax.set_global(); ax.coastlines(linewidth=0.3); ax.set_title("Candidate active-mask mismatch against canonical VIC domain")
    cb = fig.colorbar(mesh, ax=ax, orientation="horizontal", ticks=range(3), pad=0.03, shrink=0.75)
    cb.ax.set_xticklabels(("match/inactive", "canonical missing", "candidate outside canonical"))
    fig.savefig(args.output_dir / "candidate_vs_canonical_active_mask_mismatch.png", dpi=220)
    plt.close(fig)

    fig, axes = plt.subplots(2, 2, figsize=(16, 9), subplot_kw={"projection": ccrs.Robinson()}, constrained_layout=True)
    for ax, name in zip(axes.ravel(), VARIABLES):
        values = np.where(active, baseflow[name], np.nan)
        vmin, vmax = np.nanpercentile(values, (1, 99))
        mesh = map_panel(ax, lon, lat, values, name, vmin=float(vmin), vmax=float(vmax))
        fig.colorbar(mesh, ax=ax, orientation="horizontal", pad=0.03, label=name)
    fig.suptitle("Historical NIJSSEN2001-compatible fields (not used at runtime when GWM=TRUE)")
    fig.savefig(args.output_dir / "global_baseflow_compatibility_fields.png", dpi=220)
    plt.close(fig)


if __name__ == "__main__":
    main()
