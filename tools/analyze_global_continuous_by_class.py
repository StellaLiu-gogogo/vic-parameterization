#!/usr/bin/env python3
"""Analyze strict/usable global continuous products by VIC vegetation class."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from uuid import uuid4

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import netCDF4
import numpy as np
import xarray as xr


PRODUCT_VARIABLES = {"MCD15A2H": "lai", "MOD13A1": "ndvi"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mosaic", type=Path, required=True)
    parser.add_argument("--cv", type=Path, required=True)
    parser.add_argument("--domain", type=Path, required=True)
    parser.add_argument("--year", type=int, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--figure", type=Path, required=True)
    return parser.parse_args()


def _read(variable, key) -> np.ndarray:
    values = variable[key]
    if np.ma.isMaskedArray(values):
        values = values.filled(np.nan)
    return np.asarray(values)


def _atomic_json(path: Path, payload: dict) -> None:
    if path.exists():
        raise FileExistsError(f"Refusing to overwrite report: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    temporary.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    os.replace(temporary, path)


def main() -> None:
    args = parse_args()
    if args.report.exists() or args.figure.exists():
        raise FileExistsError("Refusing to overwrite class analysis output")
    with xr.open_dataset(args.domain) as domain:
        active = np.isfinite(domain.mask.values) & (domain.mask.values > 0)
        domain_lat = domain.lat.values
        domain_lon = domain.lon.values
    with xr.open_dataset(args.cv) as cv_source:
        if not np.array_equal(cv_source.veg_class.values, np.arange(1, 17)):
            raise ValueError("Cv must contain VIC vegetation classes 1..16")
        if args.year not in cv_source.year.values:
            raise ValueError(f"Cv does not contain year {args.year}")
        if not np.allclose(cv_source.lat.values, domain_lat, rtol=0, atol=1e-10):
            raise ValueError("Cv and domain latitude differ")
        if not np.allclose(cv_source.lon.values, domain_lon, rtol=0, atol=1e-10):
            raise ValueError("Cv and domain longitude differ")

        with netCDF4.Dataset(args.mosaic) as mosaic:
            product = str(mosaic.product)
            if product not in PRODUCT_VARIABLES:
                raise ValueError(f"Unsupported mosaic product: {product}")
            if int(mosaic.year) != args.year:
                raise ValueError("Mosaic year differs from requested year")
            variable = PRODUCT_VARIABLES[product]
            if not np.allclose(mosaic.variables["lat"][:], domain_lat, rtol=0, atol=1e-10):
                raise ValueError("Mosaic and domain latitude differ")
            if not np.allclose(mosaic.variables["lon"][:], domain_lon, rtol=0, atol=1e-10):
                raise ValueError("Mosaic and domain longitude differ")

            class_reports = []
            usable_cv_coverage = np.full((16, 12), np.nan, dtype="float64")
            usable_only_fraction = np.full((16, 12), np.nan, dtype="float64")
            common_mae = np.full((16, 12), np.nan, dtype="float64")
            for class_index, veg_class in enumerate(range(1, 17)):
                cv = cv_source.Cv.sel(year=args.year, veg_class=veg_class).values
                relevant = active & np.isfinite(cv) & (cv > 0)
                relevant_cells = int(relevant.sum())
                relevant_cv = float(cv[relevant].sum())
                any_support = {
                    tier: np.zeros(active.shape, dtype=bool)
                    for tier in ("strict", "usable")
                }
                all_support = {
                    tier: relevant.copy() for tier in ("strict", "usable")
                }
                months = []
                for month_index in range(12):
                    key = (month_index, class_index, slice(None), slice(None))
                    values = {
                        tier: _read(mosaic.variables[f"{variable}_{tier}"], key)
                        for tier in ("strict", "usable")
                    }
                    supports = {
                        tier: _read(
                            mosaic.variables[f"weighted_subcell_days_{tier}"], key
                        )
                        for tier in ("strict", "usable")
                    }
                    valid = {
                        tier: relevant
                        & np.isfinite(values[tier])
                        & np.isfinite(supports[tier])
                        & (supports[tier] > 0)
                        for tier in ("strict", "usable")
                    }
                    for tier in ("strict", "usable"):
                        any_support[tier] |= valid[tier]
                        all_support[tier] &= valid[tier]
                    common = valid["strict"] & valid["usable"]
                    usable_only = valid["usable"] & ~valid["strict"]
                    delta = values["usable"][common] - values["strict"][common]
                    usable_count = int(valid["usable"].sum())
                    usable_cv = float(cv[valid["usable"]].sum())
                    usable_cv_coverage[class_index, month_index] = (
                        usable_cv / relevant_cv if relevant_cv else np.nan
                    )
                    usable_only_fraction[class_index, month_index] = (
                        int(usable_only.sum()) / usable_count if usable_count else np.nan
                    )
                    common_mae[class_index, month_index] = (
                        float(np.abs(delta).mean()) if delta.size else np.nan
                    )
                    months.append(
                        {
                            "month": month_index + 1,
                            "strict_cells": int(valid["strict"].sum()),
                            "usable_cells": usable_count,
                            "strict_cell_fraction": (
                                float(valid["strict"].sum() / relevant_cells)
                                if relevant_cells else None
                            ),
                            "usable_cell_fraction": (
                                float(usable_count / relevant_cells)
                                if relevant_cells else None
                            ),
                            "strict_cv_weighted_fraction": (
                                float(cv[valid["strict"]].sum() / relevant_cv)
                                if relevant_cv else None
                            ),
                            "usable_cv_weighted_fraction": (
                                usable_cv / relevant_cv if relevant_cv else None
                            ),
                            "usable_only_cells": int(usable_only.sum()),
                            "common_cells": int(common.sum()),
                            "common_mean_signed_difference": (
                                float(delta.mean()) if delta.size else None
                            ),
                            "common_mean_absolute_difference": (
                                float(np.abs(delta).mean()) if delta.size else None
                            ),
                            "common_p95_absolute_difference": (
                                float(np.quantile(np.abs(delta), 0.95))
                                if delta.size else None
                            ),
                        }
                    )
                class_reports.append(
                    {
                        "veg_class": veg_class,
                        "relevant_active_cells": relevant_cells,
                        "total_cv_on_active_domain": relevant_cv,
                        "strict_cells_with_any_month": int(
                            (any_support["strict"] & relevant).sum()
                        ),
                        "usable_cells_with_any_month": int(
                            (any_support["usable"] & relevant).sum()
                        ),
                        "strict_cells_with_all_months": int(all_support["strict"].sum()),
                        "usable_cells_with_all_months": int(all_support["usable"].sum()),
                        "months": months,
                    }
                )

    args.figure.parent.mkdir(parents=True, exist_ok=True)
    figure, axes = plt.subplots(3, 1, figsize=(12, 13), constrained_layout=True)
    panels = (
        (usable_cv_coverage, "usable Cv-weighted coverage", "viridis", 0, 1),
        (usable_only_fraction, "usable-only fraction of usable cells", "magma", 0, 1),
        (
            common_mae,
            f"common-cell mean absolute difference ({variable})",
            "plasma",
            0,
            float(np.nanquantile(common_mae, 0.98)),
        ),
    )
    for axis, (values, title, cmap, vmin, vmax) in zip(axes, panels):
        mesh = axis.imshow(
            values, aspect="auto", origin="lower", cmap=cmap, vmin=vmin, vmax=vmax
        )
        axis.set_xticks(np.arange(12), labels=np.arange(1, 13))
        axis.set_yticks(np.arange(16), labels=np.arange(1, 17))
        axis.set_xlabel("month")
        axis.set_ylabel("VIC vegetation class")
        axis.set_title(f"{product} {args.year}: {title}")
        figure.colorbar(mesh, ax=axis, shrink=0.8)
    figure.savefig(args.figure, dpi=180, bbox_inches="tight")
    plt.close(figure)

    report = {
        "schema_version": 1,
        "product": product,
        "variable": variable,
        "year": args.year,
        "mosaic": str(args.mosaic.resolve()),
        "cv": str(args.cv.resolve()),
        "domain": str(args.domain.resolve()),
        "relevant_definition": "active domain and Cv(year,class)>0",
        "difference_definition": "usable minus strict on common finite support",
        "classes": class_reports,
    }
    _atomic_json(args.report, report)
    print(json.dumps({"product": product, "classes": len(class_reports)}))


if __name__ == "__main__":
    main()
