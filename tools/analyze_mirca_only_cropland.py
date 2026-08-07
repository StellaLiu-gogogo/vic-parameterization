#!/usr/bin/env python3
"""Record and plot cells where MIRCA reports crops but MODIS raw12 is zero."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cartopy.crs as ccrs
import cartopy.feature as cfeature
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LogNorm
from netCDF4 import Dataset


REGIONS = {
    "Indus": (64, 82, 22, 38),
    "Ganges": (73, 92, 20, 32),
    "North China Plain": (110, 122, 30, 42),
    "Nile": (22, 40, -5, 32),
    "Mississippi": (-105, -80, 27, 50),
    "Murray-Darling": (138, 153, -38, -24),
    "South America agriculture": (-82, -45, -40, 10),
}


def summarize(mask: np.ndarray, ir: np.ndarray, rf: np.ndarray, area: np.ndarray) -> dict:
    diagnostic = ir + rf
    values = diagnostic[mask]
    return {
        "cells": int(mask.sum()),
        "mirca_max_ir_sum_ha": float(ir[mask].sum(dtype=np.float64)),
        "mirca_max_rf_sum_ha": float(rf[mask].sum(dtype=np.float64)),
        "diagnostic_separate_max_sum_ha": float(values.sum(dtype=np.float64)),
        "grid_cell_area_sum_ha": float(area[mask].sum(dtype=np.float64) / 1.0e4),
        "diagnostic_area_ha_quantiles": {
            str(q): float(np.quantile(values, q)) if values.size else None
            for q in (0.0, 0.25, 0.5, 0.75, 0.9, 0.99, 1.0)
        },
    }


def write_grid(path: Path, year: int, lat, lon, mask, ir, rf) -> None:
    if path.exists():
        raise FileExistsError(f"refusing to overwrite {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(path.suffix + ".partial")
    with Dataset(partial, "w", format="NETCDF4") as output:
        output.createDimension("lat", lat.size)
        output.createDimension("lon", lon.size)
        output.createVariable("lat", "f8", ("lat",))[:] = lat
        output.createVariable("lon", "f8", ("lon",))[:] = lon
        compression = {"zlib": True, "complevel": 4, "shuffle": True, "fletcher32": True}
        output.createVariable("mirca_only_mask", "i1", ("lat", "lon"), **compression)[:] = mask
        for name, values in (("mirca_max_ir_ha", ir), ("mirca_max_rf_ha", rf), ("diagnostic_separate_max_sum_ha", ir + rf)):
            variable = output.createVariable(name, "f4", ("lat", "lon"), fill_value=np.nan, **compression)
            variable.units = "ha"
            variable[:] = np.where(mask, values, np.nan)
        output.year = year
        output.definition = "active cell with MODIS LC_Type2 raw12 exactly zero and official MIRCA max_ir + max_rf > 0"
        output.warning = "max_ir + max_rf can peak in different months and is diagnostic, not simultaneous physical area"
        output.production_role = "mismatch diagnostic only; must not create or enlarge VIC crop tiles"
    partial.replace(path)


def plot_year(path: Path, year: int, lat, lon, mask, values) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    positive = values[mask]
    vmin = max(1.0, float(np.quantile(positive, 0.02)))
    vmax = float(np.quantile(positive, 0.995))
    projection = ccrs.PlateCarree()
    fig, axes = plt.subplots(2, 4, figsize=(20, 9), subplot_kw={"projection": projection}, constrained_layout=True)
    panels = [("Global", (-180, 180, -56, 84)), *REGIONS.items()]
    image = None
    for axis, (name, extent) in zip(axes.flat, panels, strict=True):
        axis.set_extent(extent, crs=projection)
        axis.add_feature(cfeature.LAND, facecolor="#eee9de", zorder=0)
        axis.add_feature(cfeature.COASTLINE, linewidth=0.45, zorder=2)
        axis.add_feature(cfeature.BORDERS, linewidth=0.25, zorder=2)
        image = axis.pcolormesh(
            lon, lat, np.where(mask, values, np.nan), transform=projection,
            cmap="YlOrRd", norm=LogNorm(vmin=vmin, vmax=vmax), shading="auto", rasterized=True,
        )
        axis.set_title(name)
    assert image is not None
    colorbar = fig.colorbar(image, ax=axes, orientation="horizontal", shrink=0.72, pad=0.035)
    colorbar.set_label("MIRCA max_ir + max_rf (ha; separate non-simultaneous maxima)")
    fig.suptitle(
        f"{year} MIRCA cropped area where MODIS LC_Type2 raw12 cropland = 0\n"
        "Mismatch diagnostic only; does not add VIC cropland area",
        fontsize=15,
    )
    fig.savefig(path, dpi=180)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--modis-root", type=Path, required=True)
    parser.add_argument("--ratio-root", type=Path, required=True)
    parser.add_argument("--domain", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--figure-root", type=Path, required=True)
    parser.add_argument("--summary", type=Path, required=True)
    args = parser.parse_args()
    if args.summary.exists():
        raise FileExistsError(f"refusing to overwrite {args.summary}")
    with Dataset(args.domain) as domain:
        active = np.ma.filled(domain["mask"][:], 0) > 0
        area = np.asarray(domain["area"][:], dtype=np.float64)
    report = {"definition": "MIRCA area positive and MODIS LC_Type2 raw12 exactly zero", "years": []}
    for year in (2005, 2010, 2015):
        modis_path = args.modis_root / f"MODIS_LC_Type2_cropland_scenarios_{year}_5min_domain_nogl_v2.nc"
        ratio_path = args.ratio_root / f"MIRCA-OS_management_ratios_{year}_5min_domain_nogl.nc"
        with Dataset(modis_path) as modis, Dataset(ratio_path) as ratios:
            lat = np.asarray(modis["lat"][:])
            lon = np.asarray(modis["lon"][:])
            crop = np.asarray(modis["crop_raw12"][:], dtype=np.float32)
            ir = np.asarray(ratios["mirca_max_ir_ha"][:], dtype=np.float32)
            rf = np.asarray(ratios["mirca_max_rf_ha"][:], dtype=np.float32)
        mask = active & (crop == 0) & ((ir + rf) > 0)
        regions = {}
        lon_grid, lat_grid = np.meshgrid(lon, lat)
        for name, (west, east, south, north) in REGIONS.items():
            region = mask & (lon_grid >= west) & (lon_grid <= east) & (lat_grid >= south) & (lat_grid <= north)
            regions[name] = summarize(region, ir, rf, area)
        report["years"].append({"year": year, "global": summarize(mask, ir, rf, area), "regions": regions})
        write_grid(args.output_root / f"MIRCA_only_MODIS_raw12_zero_{year}_5min_domain_nogl_v2.nc", year, lat, lon, mask, ir, rf)
        plot_year(args.figure_root / f"MIRCA_only_MODIS_raw12_zero_{year}_global_regions_v2.png", year, lat, lon, mask, ir + rf)
    args.summary.parent.mkdir(parents=True, exist_ok=True)
    partial = args.summary.with_suffix(args.summary.suffix + ".partial")
    partial.write_text(json.dumps(report, indent=2) + "\n")
    partial.replace(args.summary)
    print(f"wrote mismatch diagnostics for {len(report['years'])} years")


if __name__ == "__main__":
    main()
