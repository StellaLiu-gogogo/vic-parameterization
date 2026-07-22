#!/usr/bin/env python3
"""Build compressed annual-dynamic and long-term-static Cv intermediates."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cartopy.crs as ccrs
import matplotlib.pyplot as plt
import numpy as np
import xarray as xr

from vic_parameter.landcover_stream import write_cv_products_streaming


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--annual-root", type=Path, required=True)
    parser.add_argument("--start-year", type=int, default=2003)
    parser.add_argument("--end-year", type=int, default=2022)
    parser.add_argument("--dynamic-output", type=Path, required=True)
    parser.add_argument("--static-output", type=Path, required=True)
    parser.add_argument("--map", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    for path in (args.dynamic_output, args.static_output, args.map, args.report):
        if path.exists():
            raise FileExistsError(f"Refusing to overwrite: {path}")
    years = list(range(args.start_year, args.end_year + 1))
    paths = [args.annual_root / f"MCD12Q1_LC_Type2_{year}_os40_v2.nc" for year in years]
    missing = [str(path) for path in paths if not path.is_file()]
    if missing:
        raise FileNotFoundError(missing[0])
    stream_report = write_cv_products_streaming(
        paths, years, args.dynamic_output, args.static_output
    )
    with xr.open_dataset(args.static_output) as static_source:
        static = static_source.load()
        cv = static.Cv.values
        dominant = np.full(cv.shape[1:], np.nan, dtype="float32")
        active = np.isfinite(cv).any(axis=0)
        dominant[active] = np.argmax(cv[:, active], axis=0) + 1
        maximum = np.nanmax(cv, axis=0)
        richness = np.sum(cv > 0, axis=0).astype("float32")
        projection = ccrs.Robinson()
        fig, axes = plt.subplots(1, 3, figsize=(18, 6), subplot_kw={"projection": projection}, constrained_layout=True)
        panels = [
            (dominant, "Dominant static VIC class", "tab20", 1, 16),
            (maximum, "Dominant-class fraction", "viridis", 0, 1),
            (richness, "Non-zero class count (no threshold)", "plasma", 1, 16),
        ]
        for axis, (data, title, cmap, lower, upper) in zip(axes, panels):
            mesh = axis.pcolormesh(static.lon, static.lat, data, shading="nearest", cmap=cmap, vmin=lower, vmax=upper, transform=ccrs.PlateCarree())
            axis.coastlines(resolution="110m", linewidth=0.4); axis.set_global(); axis.set_title(title)
            fig.colorbar(mesh, ax=axis, shrink=0.65)
        args.map.parent.mkdir(parents=True, exist_ok=True)
        temporary_map = args.map.with_suffix(args.map.suffix + ".partial")
        fig.savefig(temporary_map, dpi=180, format="png", bbox_inches="tight")
        plt.close(fig); temporary_map.replace(args.map)
        report = {
            "start_year": args.start_year,
            "end_year": args.end_year,
            "static": stream_report["static"],
            "dynamic_by_year": stream_report["dynamic_by_year"],
            "dynamic_time_resolution": "annual",
            "monthly_interface_rule": "repeat annual Cv for 12 months without interpolation",
            "small_fraction_threshold": None,
        }
        args.report.parent.mkdir(parents=True, exist_ok=True)
        temporary_report = args.report.with_suffix(args.report.suffix + ".partial")
        temporary_report.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
        temporary_report.replace(args.report)
        static.close()
    print(json.dumps({"static": stream_report["static"], "years": len(years)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
