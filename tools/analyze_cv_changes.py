#!/usr/bin/env python3
"""Analyze observed 2003-2022 interannual changes in normalized MODIS Cv."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cartopy.crs as ccrs
import matplotlib.pyplot as plt
import numpy as np
import xarray as xr

from vic_parameter.netcdf import write_netcdf_atomic


def read_cv(path: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    with xr.open_dataset(path) as source:
        fractions = source.class_fraction.values.astype("float32")
        valid = source.valid_fraction.values.astype("float32")
        cv = np.full(fractions.shape, np.nan, dtype="float32")
        np.divide(fractions, valid[None, :, :], out=cv, where=valid[None, :, :] > 0)
        return cv, valid > 0, source.lat.values.copy(), source.lon.values.copy()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--annual-root", type=Path, required=True)
    parser.add_argument("--domain", type=Path, required=True)
    parser.add_argument("--start-year", type=int, default=2003)
    parser.add_argument("--end-year", type=int, default=2022)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--map", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    for path in (args.output, args.map, args.report):
        if path.exists():
            raise FileExistsError(f"Refusing to overwrite: {path}")
    years = list(range(args.start_year, args.end_year + 1))
    paths = [
        args.annual_root / f"MCD12Q1_LC_Type2_{year}_os40_v2.nc" for year in years
    ]
    missing = [str(path) for path in paths if not path.is_file()]
    if missing:
        raise FileNotFoundError(f"Missing annual inputs: {missing[:3]}")
    with xr.open_dataset(args.domain) as domain:
        active_domain = np.isfinite(domain.mask.values) & (domain.mask.values > 0)
        domain_lat = domain.lat.values.copy()
        domain_lon = domain.lon.values.copy()

    previous, previous_valid, lat, lon = read_cv(paths[0])
    if not np.allclose(lat, domain_lat, rtol=0, atol=1e-10) or not np.allclose(
        lon, domain_lon, rtol=0, atol=1e-10
    ):
        raise ValueError("Annual products and domain use different grids")
    class_min = previous.copy()
    class_max = previous.copy()
    class_abs_sum = np.zeros(previous.shape, dtype="float32")
    tvd_sum = np.zeros(previous.shape[1:], dtype="float64")
    tvd_max = np.zeros(previous.shape[1:], dtype="float32")
    pair_count = np.zeros(previous.shape[1:], dtype="uint8")
    valid_year_count = (previous_valid & active_domain).astype("uint8")
    yearly = []

    for index in range(1, len(years)):
        current, current_valid, current_lat, current_lon = read_cv(paths[index])
        if not np.array_equal(current_lat, lat) or not np.array_equal(current_lon, lon):
            raise ValueError(f"Coordinate mismatch in {paths[index]}")
        common = active_domain & previous_valid & current_valid
        absolute = np.abs(current - previous)
        tvd = 0.5 * np.nansum(absolute, axis=0)
        tvd_sum[common] += tvd[common]
        tvd_max[common] = np.maximum(tvd_max[common], tvd[common])
        pair_count[common] += 1
        class_abs_sum[:, common] += absolute[:, common]
        finite_current = np.isfinite(current)
        class_min = np.where(
            finite_current & (np.isnan(class_min) | (current < class_min)), current, class_min
        )
        class_max = np.where(
            finite_current & (np.isnan(class_max) | (current > class_max)), current, class_max
        )
        valid_year_count += (current_valid & active_domain).astype("uint8")
        values = tvd[common]
        yearly.append(
            {
                "from_year": years[index - 1],
                "to_year": years[index],
                "common_active_cells": int(common.sum()),
                "mean_total_variation": float(values.mean()),
                "median_total_variation": float(np.median(values)),
                "p95_total_variation": float(np.quantile(values, 0.95)),
                "maximum_total_variation": float(values.max()),
                "fraction_cells_change_gt_0_01": float((values > 0.01).mean()),
                "fraction_cells_change_gt_0_05": float((values > 0.05).mean()),
                "fraction_cells_change_gt_0_10": float((values > 0.10).mean()),
            }
        )
        previous, previous_valid = current, current_valid

    mean_tvd = np.full(tvd_max.shape, np.nan, dtype="float32")
    np.divide(tvd_sum, pair_count, out=mean_tvd, where=pair_count > 0)
    mean_class_abs = np.full(class_abs_sum.shape, np.nan, dtype="float32")
    np.divide(
        class_abs_sum,
        pair_count[None, :, :],
        out=mean_class_abs,
        where=pair_count[None, :, :] > 0,
    )
    longterm_range = 0.5 * np.nansum(class_max - class_min, axis=0).astype("float32")
    no_support = pair_count == 0
    tvd_max[no_support] = np.nan
    longterm_range[valid_year_count == 0] = np.nan
    result = xr.Dataset(
        {
            "mean_interannual_total_variation": (("lat", "lon"), mean_tvd),
            "maximum_interannual_total_variation": (("lat", "lon"), tvd_max),
            "longterm_composition_range": (("lat", "lon"), longterm_range),
            "mean_absolute_change_by_class": (
                ("veg_class", "lat", "lon"), mean_class_abs
            ),
            "valid_year_pair_count": (("lat", "lon"), pair_count),
            "valid_year_count": (("lat", "lon"), valid_year_count),
        },
        coords={"veg_class": np.arange(1, 17, dtype="int16"), "lat": lat, "lon": lon},
        attrs={
            "title": "Observed interannual change in normalized MCD12Q1 LC_Type2 Cv",
            "metric": "total variation = 0.5 * sum(abs(Cv[t] - Cv[t-1]))",
            "start_year": years[0],
            "end_year": years[-1],
            "monthly_change_note": "MCD12Q1 is annual; no observed monthly Cv exists",
        },
    )
    for name in (
        "mean_interannual_total_variation", "maximum_interannual_total_variation",
        "longterm_composition_range", "mean_absolute_change_by_class",
    ):
        result[name].attrs["units"] = "fraction"
    write_netcdf_atomic(result, args.output)

    common_all = active_domain & (pair_count > 0)
    class_summary = []
    for veg_class in range(16):
        values = mean_class_abs[veg_class, common_all]
        class_summary.append(
            {
                "veg_class": veg_class + 1,
                "mean_absolute_interannual_change": float(np.nanmean(values)),
                "p95_absolute_interannual_change": float(np.nanquantile(values, 0.95)),
            }
        )
    report = {
        "start_year": years[0],
        "end_year": years[-1],
        "active_domain_cells": int(active_domain.sum()),
        "cells_with_at_least_one_year_pair": int(common_all.sum()),
        "mean_of_cell_mean_interannual_total_variation": float(np.nanmean(mean_tvd[common_all])),
        "p95_of_cell_mean_interannual_total_variation": float(np.nanquantile(mean_tvd[common_all], 0.95)),
        "mean_longterm_composition_range": float(np.nanmean(longterm_range[active_domain])),
        "p95_longterm_composition_range": float(np.nanquantile(longterm_range[active_domain], 0.95)),
        "yearly_transitions": yearly,
        "class_summary": class_summary,
        "monthly_change": None,
        "monthly_change_reason": "MCD12Q1 provides annual, not monthly, land-cover observations",
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    temporary_report = args.report.with_suffix(args.report.suffix + ".partial")
    temporary_report.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    temporary_report.replace(args.report)

    projection = ccrs.Robinson()
    fig, axes = plt.subplots(1, 3, figsize=(18, 6), subplot_kw={"projection": projection}, constrained_layout=True)
    panels = [
        (mean_tvd, "Mean annual composition change"),
        (tvd_max, "Maximum one-year composition change"),
        (longterm_range, "2003–2022 composition range"),
    ]
    for axis, (data, title) in zip(axes, panels):
        values = data[active_domain & np.isfinite(data)]
        limit = float(np.quantile(values, 0.99)) if values.size else 1.0
        mesh = axis.pcolormesh(lon, lat, np.ma.masked_where(~active_domain, data), shading="nearest", cmap="magma", vmin=0, vmax=limit, transform=ccrs.PlateCarree())
        axis.coastlines(resolution="110m", linewidth=0.4)
        axis.set_global(); axis.set_title(title)
        fig.colorbar(mesh, ax=axis, shrink=0.65, label="Cv fraction")
    args.map.parent.mkdir(parents=True, exist_ok=True)
    temporary_map = args.map.with_suffix(args.map.suffix + ".partial")
    fig.savefig(temporary_map, dpi=180, format="png", bbox_inches="tight")
    plt.close(fig); temporary_map.replace(args.map)
    result.close()
    print(json.dumps({k: v for k, v in report.items() if k not in {"yearly_transitions", "class_summary"}}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
