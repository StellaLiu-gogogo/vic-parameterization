#!/usr/bin/env python3
"""Summarize seasonal and interannual variability of a continuous MODIS field."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import xarray as xr


def _weighted_spatial_mean(field: xr.DataArray, weight: xr.DataArray) -> xr.DataArray:
    valid_weight = weight.where(np.isfinite(field), 0)
    numerator = (field.fillna(0) * valid_weight).sum(("lat", "lon"))
    denominator = valid_weight.sum(("lat", "lon"))
    return xr.where(denominator > 0, numerator / denominator, np.nan)


def _linear_trend_per_decade(values: np.ndarray) -> float | None:
    finite = np.isfinite(values)
    if finite.sum() < 3:
        return None
    x = np.arange(values.size, dtype=float)[finite]
    slope = np.polyfit(x, values[finite], 1)[0]
    return float(slope * 10)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dynamic", type=Path, required=True)
    parser.add_argument("--variable", required=True)
    parser.add_argument("--tier", choices=("strict", "usable"), default="usable")
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--figure", type=Path, required=True)
    args = parser.parse_args()
    for path in (args.report, args.figure):
        if path.exists():
            raise FileExistsError(f"Refusing to overwrite: {path}")

    field_name = f"{args.variable}_{args.tier}"
    weight_name = f"weighted_subcell_days_{args.tier}"
    with xr.open_dataset(args.dynamic) as source:
        if source.sizes.get("time") != 240:
            raise ValueError("Expected a continuous 240-month time axis")
        field = source[field_name].load()
        weight = source[weight_name].load()

    spatial_mean = _weighted_spatial_mean(field, weight)
    classes = spatial_mean.veg_class.values.astype(int)
    months = np.arange(1, 13)
    climatology = np.full((len(classes), 12), np.nan)
    interannual_std = np.full_like(climatology, np.nan)
    interannual_range = np.full_like(climatology, np.nan)
    adjacent_year_mad = np.full_like(climatology, np.nan)
    trend_per_decade = np.full_like(climatology, np.nan)
    records = []

    for class_index, veg_class in enumerate(classes):
        class_series = spatial_mean.sel(veg_class=veg_class)
        class_record = {"veg_class": int(veg_class), "months": []}
        for month_index, month in enumerate(months):
            values = class_series.where(
                class_series.time.dt.month == month, drop=True
            ).values.astype(float)
            finite = values[np.isfinite(values)]
            if finite.size:
                climatology[class_index, month_index] = finite.mean()
                interannual_std[class_index, month_index] = finite.std(ddof=0)
                interannual_range[class_index, month_index] = finite.max() - finite.min()
            pairs = np.isfinite(values[1:]) & np.isfinite(values[:-1])
            if pairs.any():
                adjacent_year_mad[class_index, month_index] = np.abs(
                    values[1:][pairs] - values[:-1][pairs]
                ).mean()
            trend = _linear_trend_per_decade(values)
            if trend is not None:
                trend_per_decade[class_index, month_index] = trend
            class_record["months"].append(
                {
                    "month": int(month),
                    "valid_years": int(finite.size),
                    "spatial_mean_climatology": (
                        float(climatology[class_index, month_index])
                        if finite.size else None
                    ),
                    "interannual_standard_deviation": (
                        float(interannual_std[class_index, month_index])
                        if finite.size else None
                    ),
                    "interannual_range": (
                        float(interannual_range[class_index, month_index])
                        if finite.size else None
                    ),
                    "mean_absolute_adjacent_year_change": (
                        float(adjacent_year_mad[class_index, month_index])
                        if pairs.any() else None
                    ),
                    "linear_trend_per_decade": trend,
                }
            )
        finite_climatology = climatology[class_index][
            np.isfinite(climatology[class_index])
        ]
        class_record["seasonal_amplitude_of_spatial_mean"] = (
            float(finite_climatology.max() - finite_climatology.min())
            if finite_climatology.size else None
        )
        records.append(class_record)

    args.figure.parent.mkdir(parents=True, exist_ok=True)
    figure, axes = plt.subplots(2, 2, figsize=(15, 10), constrained_layout=True)
    panels = (
        (climatology, "Spatial mean climatology", "albedo"),
        (interannual_std, "Interannual standard deviation", "albedo"),
        (adjacent_year_mad, "Mean absolute adjacent-year change", "albedo"),
        (trend_per_decade, "Linear trend per decade", "albedo / decade"),
    )
    for axis, (values, title, label) in zip(axes.flat, panels):
        if "trend" in title.lower():
            limit = np.nanquantile(np.abs(values), 0.98)
            image = axis.imshow(
                values, aspect="auto", cmap="RdBu_r", vmin=-limit, vmax=limit
            )
        else:
            image = axis.imshow(values, aspect="auto", cmap="viridis")
        axis.set_xticks(np.arange(12), months)
        axis.set_yticks(np.arange(len(classes)), classes)
        axis.set_xlabel("month")
        axis.set_ylabel("VIC vegetation class")
        axis.set_title(title)
        figure.colorbar(image, ax=axis, shrink=0.8, label=label)
    figure.suptitle(
        f"2003–2022 {args.variable} {args.tier}: h18v03 temporal variability"
    )
    figure.savefig(args.figure, dpi=180)
    plt.close(figure)

    report = {
        "schema_version": 1,
        "source": str(args.dynamic),
        "variable": args.variable,
        "tier": args.tier,
        "spatial_mean_weighting": weight_name,
        "years": "2003-2022",
        "classes": records,
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.report.with_suffix(args.report.suffix + ".partial")
    temporary.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    temporary.replace(args.report)
    print(json.dumps({"classes": len(records), "months": 12}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
