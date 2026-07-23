#!/usr/bin/env python3
"""Derive both QA tiers of monthly VIC fcanopy from monthly NDVI."""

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


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--map-dir", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    for path in (args.output, args.map_dir, args.report):
        if path.exists():
            raise FileExistsError(f"Refusing to overwrite: {path}")

    output = xr.Dataset()
    reports: list[dict] = []
    with xr.open_dataset(args.input) as source:
        for tier in ("strict", "usable"):
            derived = fcanopy_from_ndvi(source[f"ndvi_{tier}"])
            for name in derived.data_vars:
                output[f"{name}_{tier}"] = derived[name].load()
            for support in ("weighted_subcell_days", "valid_temporal_days"):
                output[f"{support}_{tier}"] = source[f"{support}_{tier}"].load()
        output.attrs.update(
            source.attrs,
            title="Monthly class-conditioned linear NDVI-derived VIC fcanopy pilot",
            source_ndvi=str(args.input.resolve()),
            formula="fcanopy = clip((NDVI - 0.1) / (0.8 - 0.1), 0.01, 1.0)",
            relationship="linear; normalized NDVI is not squared",
        )

    args.map_dir.mkdir(parents=True, exist_ok=False)
    projection = ccrs.PlateCarree()
    for month in output.month.values:
        month_report = {"month": int(month)}
        for tier in ("strict", "usable"):
            field = output[f"fcanopy_{tier}"].sel(month=month)
            valid = np.isfinite(field.values)
            valid_count = int(valid.sum())
            low = int(output[f"clipped_to_minimum_{tier}"].sel(month=month).sum())
            high = int(output[f"clipped_to_maximum_{tier}"].sel(month=month).sum())
            month_report[tier] = {
                **vegetation_field_report(field, variable="fcanopy"),
                "clipped_to_minimum_cells": low,
                "clipped_to_maximum_cells": high,
                "fraction_clipped_to_minimum": low / valid_count if valid_count else None,
                "fraction_clipped_to_maximum": high / valid_count if valid_count else None,
            }
        reports.append(month_report)

        field = output["fcanopy_usable"].sel(month=month)
        figure, axes = plt.subplots(
            4, 4, figsize=(15, 13), subplot_kw={"projection": projection},
            constrained_layout=True,
        )
        extent = [
            float(field.lon.min()), float(field.lon.max()),
            float(field.lat.min()), float(field.lat.max()),
        ]
        mesh = None
        for veg_class, axis in enumerate(axes.flat, start=1):
            mesh = axis.pcolormesh(
                field.lon, field.lat, field.sel(veg_class=veg_class),
                shading="nearest", cmap="YlGn", vmin=0.01, vmax=1,
                transform=projection,
            )
            axis.coastlines(resolution="110m", linewidth=0.4)
            axis.set_extent(extent, crs=projection)
            axis.set_title(f"VIC class {veg_class}")
        figure.colorbar(mesh, ax=axes, shrink=0.55, label="linear fcanopy")
        figure.suptitle(f"NDVI-derived fcanopy 2003-{int(month):02d}; usable QA")
        figure.savefig(
            args.map_dir / f"fcanopy_2003{int(month):02d}_h18v03.png", dpi=160
        )
        plt.close(figure)

    write_netcdf_atomic(output, args.output)
    report = {
        "source": str(args.input.resolve()),
        "formula": output.attrs["formula"],
        "months": reports,
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.report.with_suffix(args.report.suffix + ".partial")
    temporary.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    temporary.replace(args.report)
    output.close()
    print(json.dumps({"months": len(reports), "qa_tiers": ["strict", "usable"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
