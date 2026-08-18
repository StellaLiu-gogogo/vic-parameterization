#!/usr/bin/env python3
"""Summarize A1 nearest formal-crop donor distances by cells and crop area."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib.pyplot as plt
import netCDF4
import numpy as np

from vic_parameter.human_impact.crop_canopy import cell_area_km2

PRODUCTS = ("lai", "fcanopy", "albedo")
THRESHOLDS = (25, 50, 100, 250, 500, 1000)
QUANTILES = (0.5, 0.9, 0.95, 0.99)


def weighted_quantiles(values: np.ndarray, weights: np.ndarray) -> dict[str, float]:
    order = np.argsort(values)
    values = values[order]
    weights = weights[order]
    cumulative = np.cumsum(weights)
    if not len(values) or cumulative[-1] <= 0:
        return {f"p{int(q * 100)}": float("nan") for q in QUANTILES}
    return {
        f"p{int(q * 100)}": float(values[min(np.searchsorted(cumulative, cumulative[-1] * q), len(values) - 1)])
        for q in QUANTILES
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--coverage", type=Path, required=True)
    parser.add_argument("--canopy", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--figure", type=Path, required=True)
    args = parser.parse_args()
    if args.report.exists() or args.figure.exists():
        raise FileExistsError("refusing to overwrite distance QA")

    with netCDF4.Dataset(args.coverage) as coverage, netCDF4.Dataset(args.canopy) as canopy:
        lat = np.asarray(coverage["lat"][:]); lon = np.asarray(coverage["lon"][:])
        maximum_crop = np.zeros((len(lat), len(lon)), dtype="float32")
        for year in range(20):
            crop = np.ma.asarray(coverage["candidate_crop_fraction"][year]).astype("float32").filled(0)
            maximum_crop = np.maximum(maximum_crop, crop)
        area_weight = maximum_crop * cell_area_km2(lat, lon)
        summary = {}
        figure_values = None
        for product in PRODUCTS:
            monthly = []
            combined_values = []; combined_weights = []
            for month in range(12):
                distance = np.ma.asarray(canopy[f"{product}_nearest_crop_distance_km"][month]).astype("float32").filled(np.nan)
                valid = np.isfinite(distance) & (area_weight > 0)
                values = distance[valid].astype("float64")
                weights = area_weight[valid].astype("float64")
                combined_values.append(values); combined_weights.append(weights)
                monthly.append({
                    "month": month + 1,
                    "cells": int(valid.sum()),
                    "cell_quantiles_km": {f"p{int(q * 100)}": float(np.quantile(values, q)) for q in QUANTILES},
                    "crop_area_weighted_quantiles_km": weighted_quantiles(values, weights),
                    "cells_within_threshold_km": {str(limit): int(np.sum(values <= limit)) for limit in THRESHOLDS},
                    "crop_area_fraction_within_threshold_km": {str(limit): float(weights[values <= limit].sum() / weights.sum()) for limit in THRESHOLDS},
                })
            values = np.concatenate(combined_values); weights = np.concatenate(combined_weights)
            summary[product] = {
                "all_months_cell_quantiles_km": {f"p{int(q * 100)}": float(np.quantile(values, q)) for q in QUANTILES},
                "all_months_crop_area_weighted_quantiles_km": weighted_quantiles(values, weights),
                "all_months_crop_area_fraction_within_threshold_km": {str(limit): float(weights[values <= limit].sum() / weights.sum()) for limit in THRESHOLDS},
                "monthly": monthly,
            }
            if product == "albedo":
                figure_values, figure_weights = values, weights

    args.figure.parent.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5))
    bins = np.linspace(0, 1500, 61)
    axes[0].hist(figure_values, bins=bins, color="#2a6f97")
    axes[0].axvline(500, color="#c44536", linestyle="--", label="500 km candidate")
    axes[0].set(xlabel="Nearest formal crop donor distance (km)", ylabel="Cell-month count", title="Unweighted cells")
    axes[0].legend()
    axes[1].hist(figure_values, bins=bins, weights=figure_weights / 1e4, color="#588157")
    axes[1].axvline(500, color="#c44536", linestyle="--")
    axes[1].set(xlabel="Nearest formal crop donor distance (km)", ylabel="Maximum Candidate-L crop area weight (Mha)", title="Crop-area weighted")
    fig.suptitle("A1 albedo nearest formal-crop donor distance, all calendar months")
    fig.savefig(args.figure, dpi=180, bbox_inches="tight")
    plt.close(fig)

    payload = {
        "schema_version": 1,
        "status": "distance_QA_complete",
        "weighting": "maximum annual Candidate-L crop fraction times spherical cell area; repeated for each calendar month",
        "thresholds_km": list(THRESHOLDS),
        "products": summary,
        "figure": str(args.figure.resolve()),
        "scientific_status": "diagnostic for deciding whether to accept the 500 km candidate",
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(payload, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
