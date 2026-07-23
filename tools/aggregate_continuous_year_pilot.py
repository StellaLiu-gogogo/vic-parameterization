#!/usr/bin/env python3
"""Aggregate and visualize one full tile-year continuous-MODIS pilot."""

from __future__ import annotations

import argparse
import calendar
import json
from pathlib import Path

import cartopy.crs as ccrs
import matplotlib.pyplot as plt
import numpy as np

from vic_parameter.modis.tile_year import PRODUCT_KEYS, aggregate_tile_year_monthly
from vic_parameter.modis.continuous import CONTINUOUS_PRODUCTS
from vic_parameter.netcdf import write_netcdf_atomic
from vic_parameter.vegetation_qa import vegetation_field_report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--product", choices=sorted(PRODUCT_KEYS), required=True)
    parser.add_argument("--year", type=int, required=True)
    parser.add_argument("--tile", required=True)
    parser.add_argument("--raw-root", type=Path, required=True)
    parser.add_argument("--mcd12-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--map-dir", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--oversample", type=int, default=20)
    parser.add_argument("--allow-missing-doy", type=int, action="append", default=[])
    args = parser.parse_args()
    if args.output.exists() or args.report.exists() or args.map_dir.exists():
        raise FileExistsError("Refusing to overwrite pilot output/report/map directory")
    files = sorted((args.raw_root / args.product / str(args.year) / args.tile).glob("*.hdf"))
    land_cover = sorted((args.mcd12_root / "MCD12Q1" / str(args.year) / args.tile).glob("*.hdf"))
    if len(land_cover) != 1:
        raise ValueError(f"Expected one MCD12 file, found {land_cover}")
    dataset = aggregate_tile_year_monthly(
        files, land_cover[0], product=args.product, year=args.year,
        oversample=args.oversample,
        allowed_missing_doys=set(args.allow_missing_doy),
    )
    variable = CONTINUOUS_PRODUCTS[PRODUCT_KEYS[args.product]].output_name
    physics_variable = {
        "lai": "lai", "albedo_wsa": "albedo_wsa", "ndvi": "ndvi"
    }[variable]
    reports = []
    args.map_dir.mkdir(parents=True, exist_ok=False)
    projection = ccrs.PlateCarree()
    for month in range(1, 13):
        month_report = {"month": month, "calendar_days": calendar.monthrange(args.year, month)[1]}
        for tier in ("strict", "usable"):
            field = dataset[f"{variable}_{tier}"].sel(month=month)
            support_days = dataset[f"valid_temporal_days_{tier}"].sel(month=month)
            month_report[tier] = vegetation_field_report(
                field, variable=physics_variable,
                expected_temporal_days=month_report["calendar_days"],
                valid_temporal_days=support_days,
            )
        reports.append(month_report)
        field = dataset[f"{variable}_usable"].sel(month=month)
        finite = field.values[np.isfinite(field.values)]
        lower = float(np.quantile(finite, 0.02)) if finite.size else 0
        upper = float(np.quantile(finite, 0.98)) if finite.size else 1
        fig, axes = plt.subplots(4, 4, figsize=(15, 13), subplot_kw={"projection": projection}, constrained_layout=True)
        extent = [float(field.lon.min()), float(field.lon.max()), float(field.lat.min()), float(field.lat.max())]
        mesh = None
        for veg_class, axis in enumerate(axes.flat, start=1):
            mesh = axis.pcolormesh(field.lon, field.lat, field.sel(veg_class=veg_class), shading="nearest", cmap="viridis", vmin=lower, vmax=upper, transform=projection)
            axis.coastlines(resolution="110m", linewidth=0.4); axis.set_extent(extent, crs=projection)
            axis.set_title(f"VIC class {veg_class}")
        fig.colorbar(mesh, ax=axes, shrink=0.55, label=variable)
        fig.suptitle(f"{args.product} {args.year}-{month:02d} {args.tile}: usable QA")
        fig.savefig(args.map_dir / f"{args.product}_{args.year}{month:02d}_{args.tile}.png", dpi=160)
        plt.close(fig)
    write_netcdf_atomic(dataset, args.output)
    report = {
        "product": args.product, "year": args.year, "tile": args.tile,
        "source_files": len(files), "oversample": args.oversample,
        "allowed_missing_doys": sorted(set(args.allow_missing_doy)),
        "months": reports,
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.report.with_suffix(args.report.suffix + ".partial")
    temporary.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    temporary.replace(args.report)
    dataset.close(); print(json.dumps({"product": args.product, "months": 12, "source_files": len(files)}, sort_keys=True)); return 0


if __name__ == "__main__":
    raise SystemExit(main())
