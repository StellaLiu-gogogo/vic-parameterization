#!/usr/bin/env python3
"""Compare strict and usable QA tiers in a monthly vegetation pilot."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cartopy.crs as ccrs
import matplotlib.pyplot as plt
import numpy as np
import xarray as xr

from vic_parameter.netcdf import write_netcdf_atomic


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--variable", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--map", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    for path in (args.output, args.map, args.report):
        if path.exists():
            raise FileExistsError(f"Refusing to overwrite: {path}")

    with xr.open_dataset(args.input) as source:
        strict = source[f"{args.variable}_strict"].load()
        usable = source[f"{args.variable}_usable"].load()
    strict_valid = np.isfinite(strict)
    usable_valid = np.isfinite(usable)
    common = strict_valid & usable_valid
    gain = usable_valid & ~strict_valid
    difference = (usable - strict).where(common)
    diagnostic = xr.Dataset(
        {
            "usable_coverage_gain_fraction": gain.mean("veg_class").astype("float32"),
            "common_valid_fraction": common.mean("veg_class").astype("float32"),
            "mean_absolute_difference": abs(difference).mean(
                "veg_class", skipna=True
            ).astype("float32"),
            "mean_signed_difference": difference.mean(
                "veg_class", skipna=True
            ).astype("float32"),
        },
        attrs={
            "source": str(args.input.resolve()),
            "variable": args.variable,
            "difference_definition": "usable minus strict where both are finite",
        },
    )

    monthly = []
    for month in strict.month.values:
        s = strict.sel(month=month).values
        u = usable.sel(month=month).values
        s_valid = np.isfinite(s)
        u_valid = np.isfinite(u)
        both = s_valid & u_valid
        delta = u[both] - s[both]
        monthly.append({
            "month": int(month),
            "strict_finite_cells": int(s_valid.sum()),
            "usable_finite_cells": int(u_valid.sum()),
            "usable_only_cells": int((u_valid & ~s_valid).sum()),
            "usable_only_fraction_of_usable": (
                float((u_valid & ~s_valid).sum() / u_valid.sum())
                if u_valid.any() else None
            ),
            "common_finite_cells": int(both.sum()),
            "common_mean_signed_difference": (
                float(delta.mean()) if delta.size else None
            ),
            "common_mean_absolute_difference": (
                float(np.abs(delta).mean()) if delta.size else None
            ),
            "common_p95_absolute_difference": (
                float(np.quantile(np.abs(delta), 0.95)) if delta.size else None
            ),
        })

    args.map.parent.mkdir(parents=True, exist_ok=True)
    projection = ccrs.PlateCarree()
    figure, axes = plt.subplots(
        3, 4, figsize=(16, 10), subplot_kw={"projection": projection},
        constrained_layout=True,
    )
    extent = [
        float(strict.lon.min()), float(strict.lon.max()),
        float(strict.lat.min()), float(strict.lat.max()),
    ]
    for month, axis in zip(strict.month.values, axes.flat):
        field = diagnostic.usable_coverage_gain_fraction.sel(month=month)
        mesh = axis.pcolormesh(
            field.lon, field.lat, field, shading="nearest", cmap="magma",
            vmin=0, vmax=1, transform=projection,
        )
        axis.coastlines(resolution="110m", linewidth=0.4)
        axis.set_extent(extent, crs=projection)
        axis.set_title(f"2003-{int(month):02d}")
    figure.colorbar(mesh, ax=axes, shrink=0.65, label="usable-only class fraction")
    figure.suptitle(f"{args.variable}: coverage gained by usable QA")
    figure.savefig(args.map, dpi=160)
    plt.close(figure)

    write_netcdf_atomic(diagnostic, args.output)
    report = {
        "source": str(args.input.resolve()),
        "variable": args.variable,
        "months": monthly,
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.report.with_suffix(args.report.suffix + ".partial")
    temporary.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    temporary.replace(args.report)
    diagnostic.close()
    print(json.dumps({"variable": args.variable, "months": len(monthly)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
