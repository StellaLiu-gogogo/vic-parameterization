#!/usr/bin/env python3
"""Plot VIC-14 albedo direct coverage and same-cell gap-fill diagnostics."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import netCDF4
import numpy as np


CATEGORIES = ("strict_direct", "usable_increment", "same_cell_climatology", "unresolved")
LABELS = ("Strict direct", "Usable increment", "Same-cell climatology", "Unresolved")
COLORS = ("#1b6ca8", "#58a6a6", "#e9b44c", "#c44536")
CLASS_NAMES = ("ENF", "EBF", "DNF", "DBF", "Mixed forest", "Closed shrub", "Open shrub",
               "Woody savanna", "Savanna", "Grassland", "Wetland", "Cropland", "Urban", "Barren")


def _save(fig: plt.Figure, path: Path) -> None:
    if path.exists():
        raise FileExistsError(f"refusing to overwrite {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".partial")
    fig.savefig(temporary, dpi=180, bbox_inches="tight", format="png")
    plt.close(fig)
    os.replace(temporary, path)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--map", type=Path, required=True)
    parser.add_argument("--figure-dir", type=Path, required=True)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--stride", type=int, default=4)
    args = parser.parse_args()
    if args.inventory.exists():
        raise FileExistsError(f"refusing to overwrite {args.inventory}")
    report = json.loads(args.report.read_text())
    outputs = []
    stem = "albedo_wsa_VIC14_dynamic_direct_2003_2022_strict_usable_samecell_cv_gt_0p001_noglobal"

    month = np.asarray([report["by_month"][name] for name in CATEGORIES], dtype="f8")
    month /= month.sum(axis=0, keepdims=True)
    fig, axis = plt.subplots(figsize=(12, 5), constrained_layout=True)
    axis.stackplot(np.arange(1, 13), month * 100, labels=LABELS, colors=COLORS)
    axis.set(xlabel="Calendar month", ylabel="Share of active class-cells (%)", xticks=np.arange(1, 13), ylim=(0, 100))
    axis.set_title("Exclusive albedo observation and same-cell climatology provenance")
    axis.legend(ncol=4, frameon=False, loc="lower center")
    axis.grid(axis="y", alpha=0.25)
    path = args.figure_dir / f"{stem}_global_monthly_exclusive_coverage.png"
    _save(fig, path); outputs.append(path)

    by_class = np.asarray([report["by_class"][name] for name in CATEGORIES], dtype="f8")
    denominator = by_class.sum(axis=0)
    fraction = np.divide(by_class, denominator, out=np.zeros_like(by_class), where=denominator > 0) * 100
    fig, axis = plt.subplots(figsize=(13, 6), constrained_layout=True)
    bottom = np.zeros(14)
    for values, label, color in zip(fraction, LABELS, COLORS):
        axis.bar(np.arange(14), values, bottom=bottom, label=label, color=color)
        bottom += values
    axis.set(xlabel="VIC vegetation class", ylabel="Share of active class-months (%)", ylim=(0, 100), xticks=np.arange(14))
    axis.set_xticklabels(CLASS_NAMES, rotation=40, ha="right")
    axis.set_title("VIC-14 exclusive albedo coverage; class 11 is intentionally empty")
    axis.legend(ncol=4, frameon=False)
    axis.grid(axis="y", alpha=0.25)
    path = args.figure_dir / f"{stem}_global_VIC14_class_exclusive_coverage.png"
    _save(fig, path); outputs.append(path)

    with netCDF4.Dataset(args.map) as root:
        lon = np.asarray(root["lon"][::args.stride]); lat = np.asarray(root["lat"][::args.stride])
        active = np.asarray(root["count_active"][::args.stride, ::args.stride], dtype="f4")
        maps = []
        for name in CATEGORIES:
            count = np.asarray(root[f"count_{name}"][::args.stride, ::args.stride], dtype="f4")
            maps.append(np.divide(count, active, out=np.full_like(count, np.nan), where=active > 0) * 100)
    fig, axes = plt.subplots(2, 2, figsize=(16, 7.5), constrained_layout=True)
    for axis, values, label in zip(axes.flat, maps, LABELS):
        image = axis.pcolormesh(lon, lat, values, shading="auto", cmap="magma_r", vmin=0, vmax=100, rasterized=True)
        axis.set(title=label, xlabel="Longitude", ylabel="Latitude", xlim=(-180, 180), ylim=(-56, 84))
        fig.colorbar(image, ax=axis, label="Share of active class-months (%)", shrink=0.85)
    path = args.figure_dir / f"{stem}_global_spatial_exclusive_coverage.png"
    _save(fig, path); outputs.append(path)

    active_lat = np.asarray(report["by_lat"]["strict_direct"], dtype="f8")
    for name in CATEGORIES[1:]:
        active_lat += np.asarray(report["by_lat"][name], dtype="f8")
    fig, axis = plt.subplots(figsize=(9, 5), constrained_layout=True)
    lat_full = np.linspace(-56 + 1 / 24, 84 - 1 / 24, 1680)
    for name, label, color in zip(CATEGORIES[1:], LABELS[1:], COLORS[1:]):
        values = np.asarray(report["by_lat"][name], dtype="f8")
        axis.plot(lat_full, np.divide(values, active_lat, out=np.zeros_like(values), where=active_lat > 0) * 100,
                  label=label, color=color, linewidth=1.2)
    axis.set(xlabel="Latitude", ylabel="Share of active class-months (%)", xlim=(-56, 84))
    axis.set_title("Albedo fallback demand by latitude")
    axis.legend(frameon=False); axis.grid(alpha=0.25)
    path = args.figure_dir / f"{stem}_global_latitude_fallback_demand.png"
    _save(fig, path); outputs.append(path)

    payload = {
        "schema_version": 1,
        "status": "diagnostic figures; no gap-fill decision",
        "source_report": str(args.report.resolve()),
        "source_map": str(args.map.resolve()),
        "figures": [str(path.resolve()) for path in outputs],
    }
    args.inventory.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.inventory.with_suffix(args.inventory.suffix + ".partial")
    temporary.write_text(json.dumps(payload, indent=2) + "\n")
    os.replace(temporary, args.inventory)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
