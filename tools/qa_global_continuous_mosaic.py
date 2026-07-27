#!/usr/bin/env python3
"""Create compact numeric and Cartopy QA for a global continuous mosaic."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from uuid import uuid4

import cartopy.crs as ccrs
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import netCDF4
import numpy as np
import xarray as xr

from vic_parameter.netcdf import write_netcdf_atomic


TIERS = ("strict", "usable")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--diagnostic-output", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--figure-dir", type=Path, required=True)
    parser.add_argument("--class-block", type=int, default=4)
    return parser.parse_args()


def _atomic_json(path: Path, payload: dict) -> None:
    if path.exists():
        raise FileExistsError(f"Refusing to overwrite report: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    temporary.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    os.replace(temporary, path)


def _map(
    data: np.ndarray,
    lon: np.ndarray,
    lat: np.ndarray,
    *,
    title: str,
    output: Path,
    cmap: str,
    vmin: float,
    vmax: float,
) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    figure = plt.figure(figsize=(13, 5.5))
    axis = plt.axes(projection=ccrs.Robinson())
    mesh = axis.pcolormesh(
        lon, lat, data, transform=ccrs.PlateCarree(),
        shading="auto", cmap=cmap, vmin=vmin, vmax=vmax,
    )
    axis.coastlines(linewidth=0.4)
    axis.set_global()
    axis.set_title(title)
    figure.colorbar(mesh, ax=axis, orientation="horizontal", pad=0.05, shrink=0.75)
    figure.savefig(output, dpi=180, bbox_inches="tight")
    plt.close(figure)


def _dateline_map(
    data: np.ndarray,
    lon: np.ndarray,
    lat: np.ndarray,
    *,
    title: str,
    output: Path,
    width_degrees: float = 10.0,
) -> None:
    select = max(1, int(round(width_degrees / (lon[1] - lon[0]))))
    wrapped = np.concatenate((data[:, -select:], data[:, :select]), axis=1)
    wrapped_lon = np.concatenate((lon[-select:] - 360.0, lon[:select]))
    output.parent.mkdir(parents=True, exist_ok=True)
    figure, axis = plt.subplots(figsize=(7, 8))
    mesh = axis.pcolormesh(
        wrapped_lon, lat, wrapped, shading="auto", cmap="viridis", vmin=0, vmax=12
    )
    axis.axvline(-180.0, color="red", linewidth=0.8, linestyle="--")
    axis.set_xlabel("Longitude around the antimeridian")
    axis.set_ylabel("Latitude")
    axis.set_title(title)
    figure.colorbar(mesh, ax=axis, label="months with support")
    figure.savefig(output, dpi=180, bbox_inches="tight")
    plt.close(figure)


def main() -> None:
    args = parse_args()
    targets = [args.diagnostic_output, args.report]
    if any(path.exists() for path in targets):
        raise FileExistsError("Refusing to overwrite QA diagnostic/report")
    if not args.input.is_file():
        raise FileNotFoundError(args.input)
    if not 1 <= args.class_block <= 16:
        raise ValueError("class-block must be between 1 and 16")

    with netCDF4.Dataset(args.input) as source:
        product = str(source.product)
        year = int(source.year)
        lat = np.asarray(source.variables["lat"][:], dtype="float64")
        lon = np.asarray(source.variables["lon"][:], dtype="float64")
        classes = len(source.dimensions["veg_class"])
        months = len(source.dimensions["month"])
        if classes != 16 or months != 12:
            raise ValueError("Expected 12 months and 16 vegetation classes")
        coverage_months = {
            tier: np.zeros((lat.size, lon.size), dtype="uint8") for tier in TIERS
        }
        max_contributions = {
            tier: np.zeros((lat.size, lon.size), dtype="uint16") for tier in TIERS
        }
        month_supported_cells = {tier: [] for tier in TIERS}
        for month in range(months):
            month_coverage = {
                tier: np.zeros((lat.size, lon.size), dtype=bool) for tier in TIERS
            }
            for class_start in range(0, classes, args.class_block):
                class_stop = min(class_start + args.class_block, classes)
                key = (month, slice(class_start, class_stop), slice(None), slice(None))
                for tier in TIERS:
                    support = np.ma.filled(
                        source.variables[f"weighted_subcell_days_{tier}"][key], 0.0
                    )
                    count = np.asarray(
                        source.variables[f"tile_contribution_count_{tier}"][key]
                    )
                    month_coverage[tier] |= np.any(support > 0, axis=0)
                    np.maximum(
                        max_contributions[tier], np.max(count, axis=0),
                        out=max_contributions[tier],
                    )
            for tier in TIERS:
                coverage_months[tier] += month_coverage[tier]
                month_supported_cells[tier].append(int(month_coverage[tier].sum()))

    usable_gain = coverage_months["usable"].astype("int16") - coverage_months[
        "strict"
    ].astype("int16")
    diagnostic = xr.Dataset(
        {
            "coverage_months_strict": (("lat", "lon"), coverage_months["strict"]),
            "coverage_months_usable": (("lat", "lon"), coverage_months["usable"]),
            "usable_minus_strict_coverage_months": (("lat", "lon"), usable_gain),
            "max_tile_contributions_strict": (
                ("lat", "lon"), max_contributions["strict"]
            ),
            "max_tile_contributions_usable": (
                ("lat", "lon"), max_contributions["usable"]
            ),
        },
        coords={"lat": lat, "lon": lon},
        attrs={
            "product": product,
            "year": year,
            "source": str(args.input.resolve()),
            "coverage_definition": "number of months with any vegetation class support",
        },
    )
    write_netcdf_atomic(diagnostic, args.diagnostic_output)

    stem = f"{product}_{year}"
    _map(
        coverage_months["strict"], lon, lat,
        title=f"{product} {year}: strict coverage months",
        output=args.figure_dir / f"{stem}_strict_coverage_months.png",
        cmap="viridis", vmin=0, vmax=12,
    )
    _map(
        coverage_months["usable"], lon, lat,
        title=f"{product} {year}: usable coverage months",
        output=args.figure_dir / f"{stem}_usable_coverage_months.png",
        cmap="viridis", vmin=0, vmax=12,
    )
    _map(
        usable_gain, lon, lat,
        title=f"{product} {year}: usable minus strict coverage months",
        output=args.figure_dir / f"{stem}_usable_coverage_gain.png",
        cmap="magma", vmin=0, vmax=12,
    )
    _map(
        max_contributions["usable"], lon, lat,
        title=f"{product} {year}: maximum usable tile contributions",
        output=args.figure_dir / f"{stem}_usable_max_tile_contributions.png",
        cmap="plasma", vmin=0, vmax=max(2, int(max_contributions["usable"].max())),
    )
    _dateline_map(
        coverage_months["usable"], lon, lat,
        title=f"{product} {year}: usable coverage around the antimeridian",
        output=args.figure_dir / f"{stem}_usable_dateline_coverage.png",
    )
    report = {
        "schema_version": 1,
        "product": product,
        "year": year,
        "input": str(args.input.resolve()),
        "diagnostic_output": str(args.diagnostic_output.resolve()),
        "month_supported_cells": month_supported_cells,
        "coverage": {
            tier: {
                "cells_with_any_month": int((coverage_months[tier] > 0).sum()),
                "cells_with_all_12_months": int((coverage_months[tier] == 12).sum()),
                "maximum_tile_contributions": int(max_contributions[tier].max()),
                "cells_with_overlapping_tile_contributions": int(
                    (max_contributions[tier] > 1).sum()
                ),
            }
            for tier in TIERS
        },
        "usable_gain": {
            "cells": int((usable_gain > 0).sum()),
            "maximum_additional_months": int(usable_gain.max()),
            "negative_cells": int((usable_gain < 0).sum()),
        },
    }
    _atomic_json(args.report, report)
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
