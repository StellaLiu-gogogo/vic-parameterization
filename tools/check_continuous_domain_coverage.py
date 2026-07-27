#!/usr/bin/env python3
"""Quantify global continuous-product coverage on the active VIC domain."""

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
import numpy as np
import xarray as xr


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--diagnostic", type=Path, required=True)
    parser.add_argument("--domain", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--map", type=Path, required=True)
    return parser.parse_args()


def _atomic_json(path: Path, payload: dict) -> None:
    if path.exists():
        raise FileExistsError(f"Refusing to overwrite report: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    temporary.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    os.replace(temporary, path)


def main() -> None:
    args = parse_args()
    if args.report.exists() or args.map.exists():
        raise FileExistsError("Refusing to overwrite domain-coverage QA")
    with xr.open_dataset(args.diagnostic) as diagnostic, xr.open_dataset(
        args.domain
    ) as domain:
        if not np.allclose(
            diagnostic.lat.values, domain.lat.values, rtol=0, atol=1e-10
        ) or not np.allclose(
            diagnostic.lon.values, domain.lon.values, rtol=0, atol=1e-10
        ):
            raise ValueError("Diagnostic and domain coordinates differ")
        active = np.isfinite(domain.mask.values) & (domain.mask.values > 0)
        product = str(diagnostic.attrs["product"])
        year = int(diagnostic.attrs["year"])
        coverage = {
            tier: diagnostic[f"coverage_months_{tier}"].values.astype("uint8")
            for tier in ("strict", "usable")
        }
        lon = diagnostic.lon.values
        lat = diagnostic.lat.values

    active_cells = int(active.sum())
    report = {
        "schema_version": 1,
        "product": product,
        "year": year,
        "diagnostic": str(args.diagnostic.resolve()),
        "domain": str(args.domain.resolve()),
        "active_domain_cells": active_cells,
        "coverage": {},
    }
    for tier, values in coverage.items():
        domain_values = values[active]
        any_count = int((domain_values > 0).sum())
        all_count = int((domain_values == 12).sum())
        zero_count = int((domain_values == 0).sum())
        report["coverage"][tier] = {
            "cells_with_any_month": any_count,
            "fraction_with_any_month": any_count / active_cells,
            "cells_with_all_12_months": all_count,
            "fraction_with_all_12_months": all_count / active_cells,
            "cells_with_zero_months": zero_count,
            "fraction_with_zero_months": zero_count / active_cells,
            "mean_supported_months": float(domain_values.mean()),
        }

    args.map.parent.mkdir(parents=True, exist_ok=True)
    figure, axes = plt.subplots(
        1, 2, figsize=(14, 5.5),
        subplot_kw={"projection": ccrs.Robinson()},
    )
    panels = (
        (
            np.ma.masked_where(~active, coverage["usable"]),
            "usable supported months on active domain",
            "viridis", 0, 12,
        ),
        (
            np.ma.masked_where(~active, coverage["usable"] == 0),
            "active cells with zero usable months",
            "Reds", 0, 1,
        ),
    )
    for axis, (values, title, cmap, vmin, vmax) in zip(axes, panels):
        mesh = axis.pcolormesh(
            lon, lat, values, shading="auto", transform=ccrs.PlateCarree(),
            cmap=cmap, vmin=vmin, vmax=vmax,
        )
        axis.coastlines(linewidth=0.4)
        axis.set_global()
        axis.set_title(f"{product} {year}: {title}")
        figure.colorbar(mesh, ax=axis, orientation="horizontal", pad=0.05, shrink=0.8)
    figure.savefig(args.map, dpi=180, bbox_inches="tight")
    plt.close(figure)
    _atomic_json(args.report, report)
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
