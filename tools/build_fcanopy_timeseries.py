#!/usr/bin/env python3
"""Build dynamic and static linear fcanopy from validated NDVI products."""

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
from vic_parameter.vegetation_qa import vegetation_field_report


def _derive(source: xr.Dataset) -> tuple[xr.Dataset, dict]:
    output = xr.Dataset()
    statistics = {}
    for tier in ("strict", "usable"):
        result = fcanopy_from_ndvi(source[f"ndvi_{tier}"])
        output[f"fcanopy_{tier}"] = result.fcanopy
        for name in source.data_vars:
            if name.endswith(f"_{tier}") and name.startswith(
                ("weighted_subcell_days", "valid_temporal_days", "valid_year_count")
            ):
                output[name] = source[name]
        valid = np.isfinite(result.fcanopy_unclipped.values)
        count = int(valid.sum())
        low = int(result.clipped_to_minimum.sum())
        high = int(result.clipped_to_maximum.sum())
        statistics[tier] = {
            "valid_cells": count,
            "clipped_to_minimum_cells": low,
            "clipped_to_maximum_cells": high,
            "fraction_clipped_to_minimum": low / count if count else None,
            "fraction_clipped_to_maximum": high / count if count else None,
        }
    output.attrs.update(
        source.attrs,
        title=source.attrs.get("title", "").replace("NDVI", "linear fcanopy"),
        source_variable="NDVI",
        formula="fcanopy = clip((NDVI - 0.1) / (0.8 - 0.1), 0.01, 1.0)",
        relationship="linear; normalized NDVI is not squared",
    )
    return output, statistics


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dynamic-ndvi", type=Path, required=True)
    parser.add_argument("--static-ndvi", type=Path, required=True)
    parser.add_argument("--dynamic-output", type=Path, required=True)
    parser.add_argument("--static-output", type=Path, required=True)
    parser.add_argument("--map-dir", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    for path in (
        args.dynamic_output, args.static_output, args.map_dir, args.report
    ):
        if path.exists():
            raise FileExistsError(f"Refusing to overwrite: {path}")

    with xr.open_dataset(args.dynamic_ndvi) as source:
        dynamic, dynamic_stats = _derive(source.load())
    with xr.open_dataset(args.static_ndvi) as source:
        static, static_stats = _derive(source.load())
    if dynamic.sizes.get("time") != 240 or static.sizes.get("month") != 12:
        raise ValueError("Expected 240 dynamic months and 12 static months")

    monthly_qa = []
    for month in range(1, 13):
        item = {"month": month}
        for tier in ("strict", "usable"):
            item[tier] = vegetation_field_report(
                static[f"fcanopy_{tier}"].sel(month=month), variable="fcanopy"
            )
        monthly_qa.append(item)

    args.map_dir.mkdir(parents=True, exist_ok=False)
    projection = ccrs.PlateCarree()
    field = static.fcanopy_usable
    extent = [
        float(field.lon.min()), float(field.lon.max()),
        float(field.lat.min()), float(field.lat.max()),
    ]
    for month in range(1, 13):
        figure, axes = plt.subplots(
            4, 4, figsize=(15, 13), subplot_kw={"projection": projection},
            constrained_layout=True,
        )
        mesh = None
        for veg_class, axis in enumerate(axes.flat, start=1):
            mesh = axis.pcolormesh(
                field.lon, field.lat,
                field.sel(month=month, veg_class=veg_class),
                shading="nearest", cmap="YlGn", vmin=0.01, vmax=1,
                transform=projection,
            )
            axis.coastlines(resolution="110m", linewidth=0.4)
            axis.set_extent(extent, crs=projection)
            axis.set_title(f"VIC class {veg_class}")
        figure.colorbar(mesh, ax=axes, shrink=0.55, label="linear fcanopy")
        figure.suptitle(
            f"2003-2022 static fcanopy climatology month {month:02d}; usable"
        )
        figure.savefig(args.map_dir / f"fcanopy_static_month_{month:02d}.png", dpi=160)
        plt.close(figure)

    write_netcdf_atomic(dynamic, args.dynamic_output)
    write_netcdf_atomic(static, args.static_output)
    report = {
        "formula": static.attrs["formula"],
        "dynamic": dynamic_stats,
        "static": static_stats,
        "static_monthly_qa": monthly_qa,
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.report.with_suffix(args.report.suffix + ".partial")
    temporary.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    temporary.replace(args.report)
    dynamic.close()
    static.close()
    print(json.dumps({"dynamic_months": 240, "static_months": 12}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
