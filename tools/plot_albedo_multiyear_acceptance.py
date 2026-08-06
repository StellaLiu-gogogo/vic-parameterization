#!/usr/bin/env python3
"""Plot multiyear acceptance diagnostics for annual LC_Type2 albedo mosaics."""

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


REGIONS = {
    "high_latitude_north": (-180, 180, 55, 84),
    "sahara_arabia": (-20, 65, 10, 38),
    "amazon_congo": (-85, 35, -20, 15),
    "australia": (110, 155, -45, -10),
}

LC_TYPE2_NAMES = (
    "0 Water", "1 ENF", "2 EBF", "3 DNF", "4 DBF", "5 MF",
    "6 Closed shrub", "7 Open shrub", "8 Woody savanna", "9 Savanna",
    "10 Grassland", "11 Wetland", "12 Cropland", "13 Urban",
    "14 Crop-natural mosaic", "15 Non-vegetated lands",
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--qa-root", type=Path, required=True)
    parser.add_argument("--report-root", type=Path, required=True)
    parser.add_argument("--figure-dir", type=Path, required=True)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--start-year", type=int, default=2003)
    parser.add_argument("--end-year", type=int, default=2012)
    parser.add_argument("--stride", type=int, default=4)
    return parser.parse_args()


def read(variable, key=...) -> np.ndarray:
    values = variable[key]
    if np.ma.isMaskedArray(values):
        values = values.filled(np.nan)
    return np.asarray(values, dtype="float64")


def save(fig: plt.Figure, path: Path) -> None:
    if path.exists():
        raise FileExistsError(f"Refusing to overwrite: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".partial")
    fig.savefig(temporary, dpi=180, bbox_inches="tight", format="png")
    plt.close(fig)
    os.replace(temporary, path)


def map_panel(axis, lon, lat, data, title, *, extent=None, vmin=0.05, vmax=0.5, cmap="cividis"):
    mesh = axis.pcolormesh(
        lon, lat, data, transform=ccrs.PlateCarree(), shading="auto",
        cmap=cmap, vmin=vmin, vmax=vmax, rasterized=True,
    )
    axis.coastlines(resolution="110m", linewidth=0.35)
    if extent is None:
        axis.set_global()
    else:
        axis.set_extent(extent, crs=ccrs.PlateCarree())
    axis.set_title(title, fontsize=8)
    return mesh


def main() -> int:
    args = parse_args()
    years = list(range(args.start_year, args.end_year + 1))
    if args.stride < 1 or args.end_year < args.start_year:
        raise ValueError("Invalid year range or stride")
    if args.inventory.exists():
        raise FileExistsError(f"Refusing to overwrite: {args.inventory}")

    annual = []
    class_means = {"strict": [], "usable": []}
    strict_month = []
    usable_month = []
    lon = lat = None
    inputs = []
    for year in years:
        diagnostic = args.qa_root / f"MCD43A3_{year}_global_physical_qa.nc"
        physical_report = args.report_root / f"MCD43A3_{year}_global_physical_qa.json"
        coverage_report = args.report_root / f"MCD43A3_{year}_global_qa.json"
        with netCDF4.Dataset(diagnostic) as root:
            if lon is None:
                lon = read(root["lon"], slice(None, None, args.stride))
                lat = read(root["lat"], slice(None, None, args.stride))
            annual.append(read(root["annual_mean_usable"], (slice(None, None, args.stride), slice(None, None, args.stride))))
        physical = json.loads(physical_report.read_text())
        coverage = json.loads(coverage_report.read_text())
        for tier in ("strict", "usable"):
            class_means[tier].append([
                physical["class_statistics"][tier][str(klass)]["mean"]
                for klass in range(1, 17)
            ])
        strict_month.append(coverage["month_supported_cells"]["strict"])
        usable_month.append(coverage["month_supported_cells"]["usable"])
        inputs.extend([str(diagnostic.resolve()), str(physical_report.resolve()), str(coverage_report.resolve())])

    stack = np.asarray(annual)
    climatology = np.nanmean(stack, axis=0)
    variability = np.nanstd(stack, axis=0)
    output_files = []
    stem = f"MCD43A3_albedo_wsa_intermediate_LCType2_raw0_15_{args.start_year}_{args.end_year}"

    fig, axes = plt.subplots(2, 5, figsize=(18, 7.2), subplot_kw={"projection": ccrs.Robinson()}, constrained_layout=True)
    for index, (axis, year) in enumerate(zip(axes.flat, years)):
        mesh = map_panel(axis, lon, lat, stack[index], f"{year} support-weighted annual mean")
    fig.colorbar(mesh, ax=axes, orientation="horizontal", shrink=0.7, pad=0.04, label="White-sky shortwave albedo")
    path = args.figure_dir / f"{stem}_global_annual_mean_usable_direct_observation.png"
    save(fig, path); output_files.append(path)

    fig, axes = plt.subplots(1, 2, figsize=(15, 4.8), subplot_kw={"projection": ccrs.Robinson()}, constrained_layout=True)
    mesh0 = map_panel(axes[0], lon, lat, climatology, "2003-2012 usable direct-observation mean")
    mesh1 = map_panel(axes[1], lon, lat, variability, "Interannual SD of annual mean", vmin=0, vmax=0.08, cmap="magma")
    fig.colorbar(mesh0, ax=axes[0], orientation="horizontal", pad=0.04, label="Albedo")
    fig.colorbar(mesh1, ax=axes[1], orientation="horizontal", pad=0.04, label="Albedo SD")
    path = args.figure_dir / f"{stem}_global_climatology_and_interannual_variability_usable_direct_observation.png"
    save(fig, path); output_files.append(path)

    strict = np.asarray(strict_month, dtype="float64")
    usable = np.asarray(usable_month, dtype="float64")
    fig, axes = plt.subplots(1, 2, figsize=(14, 4.8), constrained_layout=True)
    x = np.arange(1, 13)
    for i, year in enumerate(years):
        axes[0].plot(x, strict[i] / 1e6, alpha=0.45, linewidth=1)
        axes[1].plot(x, (usable[i] - strict[i]) / 1e6, alpha=0.45, linewidth=1)
    axes[0].plot(x, strict.mean(axis=0) / 1e6, color="black", linewidth=2.4, label="10-year mean")
    axes[1].plot(x, (usable - strict).mean(axis=0) / 1e6, color="black", linewidth=2.4, label="10-year mean")
    axes[0].set_title("Strict direct-observation coverage")
    axes[1].set_title("Usable incremental coverage over strict")
    for axis in axes:
        axis.set(xlabel="Calendar month", ylabel="Supported grid cells (million)", xticks=x)
        axis.grid(alpha=0.25); axis.legend(frameon=False)
    path = args.figure_dir / f"{stem}_global_monthly_strict_and_usable_incremental_coverage.png"
    save(fig, path); output_files.append(path)

    usable_class = np.asarray(class_means["usable"], dtype="float64").T
    strict_class = np.asarray(class_means["strict"], dtype="float64").T
    fig, axes = plt.subplots(1, 2, figsize=(15, 7), constrained_layout=True)
    im0 = axes[0].imshow(usable_class, aspect="auto", cmap="cividis", vmin=0.05, vmax=0.5)
    im1 = axes[1].imshow(usable_class - strict_class, aspect="auto", cmap="RdBu_r", vmin=-0.04, vmax=0.04)
    for axis, title in zip(axes, ("Usable direct-observation class mean", "Usable minus strict class mean")):
        axis.set(title=title, xlabel="Year", ylabel="MCD12Q1 LC_Type2 raw class", xticks=np.arange(len(years)), yticks=np.arange(16))
        axis.set_xticklabels(years, rotation=45); axis.set_yticklabels(LC_TYPE2_NAMES)
    fig.colorbar(im0, ax=axes[0], label="Albedo"); fig.colorbar(im1, ax=axes[1], label="Albedo difference")
    path = args.figure_dir / f"{stem}_global_LCType2_class_year_strict_usable_comparison.png"
    save(fig, path); output_files.append(path)

    fig, axes = plt.subplots(2, 2, figsize=(14, 8), subplot_kw={"projection": ccrs.PlateCarree()}, constrained_layout=True)
    for axis, (name, extent) in zip(axes.flat, REGIONS.items()):
        mesh = map_panel(axis, lon, lat, climatology, name.replace("_", " ").title(), extent=extent)
    fig.colorbar(mesh, ax=axes, orientation="horizontal", shrink=0.7, pad=0.05, label="2003-2012 mean white-sky shortwave albedo")
    path = args.figure_dir / f"{stem}_regional_high_latitude_sahara_amazon_congo_australia_usable_direct_observation.png"
    save(fig, path); output_files.append(path)

    payload = {
        "schema_version": 1,
        "product_status": "annual LC_Type2 raw-class intermediate; not VIC-14 dynamic/static",
        "product": "MCD43A3 shortwave white-sky albedo",
        "years": years,
        "qa_definition": "strict and usable direct observations; usable gain is usable minus strict coverage",
        "spatial_domain": "global 5 arc-minute mosaic, latitude -56 to 84; final VIC no-Greenland mask not yet applied",
        "class_axis": "veg_class 1..16 stores LC_Type2 raw class 0..15; slot 1 is water and must be dropped during VIC-14 remapping",
        "plot_stride": args.stride,
        "inputs": inputs,
        "figures": [{"path": str(path.resolve()), "size_bytes": path.stat().st_size} for path in output_files],
    }
    args.inventory.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.inventory.with_suffix(args.inventory.suffix + ".partial")
    temporary.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    os.replace(temporary, args.inventory)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
