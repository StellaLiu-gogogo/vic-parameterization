#!/usr/bin/env python3
"""Create a physics/coverage report and class maps for one monthly field."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cartopy.crs as ccrs
import matplotlib.pyplot as plt
import numpy as np
import xarray as xr

from vic_parameter.vegetation_qa import vegetation_field_report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--field", required=True)
    parser.add_argument("--physics-variable", required=True)
    parser.add_argument("--support-field")
    parser.add_argument("--expected-days", type=int)
    parser.add_argument("--map", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    for path in (args.map, args.report):
        if path.exists():
            raise FileExistsError(f"Refusing to overwrite: {path}")
    with xr.open_dataset(args.input) as source:
        field = source[args.field].load()
        support = source[args.support_field].load() if args.support_field else None
    report = vegetation_field_report(
        field,
        variable=args.physics_variable,
        expected_temporal_days=args.expected_days,
        valid_temporal_days=support,
    )
    report.update({"input": str(args.input.resolve()), "field": args.field})

    finite = field.values[np.isfinite(field.values)]
    lower = float(np.quantile(finite, 0.02)) if finite.size else 0
    upper = float(np.quantile(finite, 0.98)) if finite.size else 1
    projection = ccrs.PlateCarree()
    fig, axes = plt.subplots(
        4, 4, figsize=(16, 13), subplot_kw={"projection": projection},
        constrained_layout=True,
    )
    extent = [float(field.lon.min()), float(field.lon.max()),
              float(field.lat.min()), float(field.lat.max())]
    mesh = None
    for veg_class, axis in enumerate(axes.flat, start=1):
        mesh = axis.pcolormesh(
            field.lon, field.lat, field.sel(veg_class=veg_class),
            shading="nearest", cmap="viridis", vmin=lower, vmax=upper,
            transform=projection,
        )
        axis.coastlines(resolution="110m", linewidth=0.4)
        axis.set_extent(extent, crs=projection)
        if extent[1] - extent[0] > 4 * (extent[3] - extent[2]):
            axis.set_aspect("auto")
        axis.set_title(f"VIC class {veg_class}")
    fig.colorbar(mesh, ax=axes, shrink=0.6, label=args.field)
    fig.suptitle(f"Monthly vegetation QA: {args.field}")
    args.map.parent.mkdir(parents=True, exist_ok=True)
    temporary_map = args.map.with_suffix(args.map.suffix + ".partial")
    fig.savefig(temporary_map, dpi=170, format="png")
    plt.close(fig)
    temporary_map.replace(args.map)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    temporary_report = args.report.with_suffix(args.report.suffix + ".partial")
    temporary_report.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    temporary_report.replace(args.report)
    print(json.dumps(report, sort_keys=True))
    return 0 if report["physics_pass"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
