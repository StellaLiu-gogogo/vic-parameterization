#!/usr/bin/env python3
"""Check annual MODIS land-cover coverage against a VIC active-cell domain."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cartopy.crs as ccrs
import matplotlib.pyplot as plt
import numpy as np
import xarray as xr


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--land-cover", type=Path, required=True)
    parser.add_argument("--domain", type=Path, required=True)
    parser.add_argument("--map", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    for path in (args.map, args.report):
        if path.exists():
            raise FileExistsError(f"Refusing to overwrite: {path}")
    with xr.open_dataset(args.land_cover) as lc, xr.open_dataset(args.domain) as domain:
        if not np.allclose(lc.lat.values, domain.lat.values, rtol=0, atol=1e-10) or not np.allclose(
            lc.lon.values, domain.lon.values, rtol=0, atol=1e-10
        ):
            raise ValueError("Land-cover and domain coordinates differ")
        active = (np.isfinite(domain.mask.values) & (domain.mask.values > 0))
        valid = lc.valid_fraction.values
        tile = lc.tile_fraction.values
        missing = active & (valid <= 0)
        partial = active & (valid > 0) & (valid < 0.999)
        values = np.zeros(active.shape, dtype="uint8")
        values[active] = 1
        values[partial] = 2
        values[missing] = 3
        missing_rows, missing_cols = np.where(missing)
        report = {
            "active_cells": int(active.sum()),
            "fully_covered_active_cells": int((active & (valid >= 0.999)).sum()),
            "partially_covered_active_cells": int(partial.sum()),
            "missing_valid_active_cells": int(missing.sum()),
            "missing_tile_active_cells": int((active & (tile <= 0)).sum()),
            "minimum_active_valid_fraction": float(valid[active].min()),
            "mean_active_valid_fraction": float(valid[active].mean()),
            "missing_bounds": None if not missing_rows.size else {
                "lon_min": float(lc.lon.values[missing_cols].min()),
                "lon_max": float(lc.lon.values[missing_cols].max()),
                "lat_min": float(lc.lat.values[missing_rows].min()),
                "lat_max": float(lc.lat.values[missing_rows].max()),
            },
        }
        lon = lc.lon.values.copy()
        lat = lc.lat.values.copy()

    projection = ccrs.Robinson()
    fig, axis = plt.subplots(figsize=(15, 7), subplot_kw={"projection": projection})
    masked = np.ma.masked_where(values == 0, values)
    mesh = axis.pcolormesh(
        lon, lat, masked, shading="nearest", transform=ccrs.PlateCarree(),
        cmap=plt.matplotlib.colors.ListedColormap(["#49a65a", "#f0a53a", "#d62728"]),
        vmin=1, vmax=3,
    )
    axis.coastlines(resolution="110m", linewidth=0.5)
    axis.set_global()
    colorbar = fig.colorbar(mesh, ax=axis, shrink=0.7, ticks=[1.33, 2, 2.67])
    colorbar.ax.set_yticklabels(["full", "partial", "missing"])
    axis.set_title("MCD12Q1 coverage on active cells of current no-Greenland VIC domain")
    args.map.parent.mkdir(parents=True, exist_ok=True)
    temporary_map = args.map.with_suffix(args.map.suffix + ".partial")
    fig.savefig(temporary_map, dpi=180, format="png", bbox_inches="tight")
    plt.close(fig)
    temporary_map.replace(args.map)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    temporary_report = args.report.with_suffix(args.report.suffix + ".partial")
    temporary_report.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    temporary_report.replace(args.report)
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
