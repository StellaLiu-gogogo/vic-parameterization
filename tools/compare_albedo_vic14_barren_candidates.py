#!/usr/bin/env python3
"""Quantify MODIS-observed versus fixed-0.2 barren albedo candidates."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from uuid import uuid4

import netCDF4
import numpy as np


REGIONS = {
    "global": (-180, 180, -56, 84),
    "sahara": (-20, 40, 10, 35),
    "arabian_peninsula": (35, 60, 12, 33),
    "central_asia": (45, 100, 30, 55),
    "australia": (110, 155, -45, -10),
}


def _read(variable, key) -> np.ndarray:
    return np.ma.asarray(variable[key]).astype("float32").filled(np.nan)


def _safe_divide(numerator: np.ndarray, denominator: np.ndarray) -> np.ndarray:
    return np.divide(numerator, denominator, out=np.full_like(numerator, np.nan, dtype="f8"), where=denominator > 0)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--observed-dynamic", type=Path, required=True)
    parser.add_argument("--fixed-dynamic", type=Path, required=True)
    parser.add_argument("--observed-static", type=Path, required=True)
    parser.add_argument("--cv", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--diagnostic", type=Path, required=True)
    parser.add_argument("--lat-block", type=int, default=24)
    args = parser.parse_args()
    if args.report.exists() or args.diagnostic.exists():
        raise FileExistsError("refusing to overwrite barren comparison")

    shape = (20, 12)
    count = np.zeros(shape, dtype="i8"); value_sum = np.zeros(shape); value_sum2 = np.zeros(shape)
    cv_sum = np.zeros(shape); cv_delta_sum = np.zeros(shape); land_count = np.zeros(shape, dtype="i8")
    provenance = np.zeros((12, 8), dtype="i8")
    region = {name: {"cv_delta_sum": np.zeros(shape), "land_count": np.zeros(shape, dtype="i8"),
                     "cv_sum": np.zeros(shape)} for name in REGIONS}
    map_sum = np.zeros((12, 1680, 4320), dtype="f8")
    map_count = np.zeros((12, 1680, 4320), dtype="u1")
    map_cv_delta = np.zeros((12, 1680, 4320), dtype="f8")
    histogram = np.zeros(1001, dtype="i8")

    with netCDF4.Dataset(args.observed_dynamic) as observed, netCDF4.Dataset(args.fixed_dynamic) as fixed, \
            netCDF4.Dataset(args.observed_static) as static, netCDF4.Dataset(args.cv) as cv:
        lat = np.asarray(observed["lat"][:]); lon = np.asarray(observed["lon"][:])
        region_masks = {name: ((lat[:, None] >= bounds[2]) & (lat[:, None] <= bounds[3])
                               & (lon[None, :] >= bounds[0]) & (lon[None, :] <= bounds[1]))
                        for name, bounds in REGIONS.items()}
        static_min = np.inf; static_max = -np.inf
        for start in range(0, 1680, args.lat_block):
            stop = min(start + args.lat_block, 1680)
            static_values = _read(static["albedo"], (slice(None), 13, slice(start, stop), slice(None)))
            valid_static = np.isfinite(static_values)
            if valid_static.any():
                static_min = min(static_min, float(static_values[valid_static].min()))
                static_max = max(static_max, float(static_values[valid_static].max()))
            for year in range(20):
                times = slice(year * 12, year * 12 + 12)
                values = _read(observed["albedo"], (times, 13, slice(start, stop), slice(None)))
                fixed_values = _read(fixed["albedo"], (times, 13, slice(start, stop), slice(None)))
                prov = np.asarray(observed["albedo_provenance"][times, 13, start:stop, :], dtype="u1")
                cv_class = _read(cv["Cv"], (year, 13, slice(start, stop), slice(None)))
                all_cv = _read(cv["Cv"], (year, slice(None), slice(start, stop), slice(None)))
                active = np.isfinite(cv_class) & (cv_class > 0)
                active12 = np.broadcast_to(active, values.shape)
                land = np.any(np.isfinite(all_cv), axis=0)
                delta = values - fixed_values
                selected = values[active12].astype("f8")
                bins = np.clip(np.rint(selected * 1000).astype("i4"), 0, 1000)
                histogram += np.bincount(bins, minlength=1001)
                for month in range(12):
                    valid = active & np.isfinite(values[month])
                    sample = values[month][valid].astype("f8")
                    count[year, month] += int(valid.sum())
                    value_sum[year, month] += sample.sum(); value_sum2[year, month] += np.square(sample).sum()
                    cv_sum[year, month] += cv_class[active].sum(dtype="f8")
                    cv_delta_sum[year, month] += np.sum(cv_class[valid] * delta[month][valid], dtype="f8")
                    land_count[year, month] += int(land.sum())
                    map_sum[month, start:stop] += np.where(valid, values[month], 0)
                    map_count[month, start:stop] += valid.astype("u1")
                    map_cv_delta[month, start:stop] += np.where(valid, cv_class * delta[month], 0)
                    provenance[month] += np.bincount(prov[month][active], minlength=8)
                    for name, mask in region_masks.items():
                        local = mask[start:stop]
                        selected_land = land & local
                        selected_active = valid & local
                        region[name]["land_count"][year, month] += int(selected_land.sum())
                        region[name]["cv_sum"][year, month] += cv_class[selected_active].sum(dtype="f8")
                        region[name]["cv_delta_sum"][year, month] += np.sum(
                            cv_class[selected_active] * delta[month][selected_active], dtype="f8")

    mean = _safe_divide(value_sum, count)
    variance = np.maximum(_safe_divide(value_sum2, count) - np.square(mean), 0)
    grid_delta = _safe_divide(cv_delta_sum, land_count)
    barren_weighted_delta = _safe_divide(cv_delta_sum, cv_sum)
    cumulative = np.cumsum(histogram); total = cumulative[-1]
    quantiles = {}
    for label, fraction in (("p01", 0.01), ("p05", 0.05), ("p50", 0.5), ("p95", 0.95), ("p99", 0.99)):
        quantiles[label] = float(np.searchsorted(cumulative, total * fraction) / 1000)

    args.diagnostic.parent.mkdir(parents=True, exist_ok=True)
    temporary_nc = args.diagnostic.with_name(f".{args.diagnostic.name}.{uuid4().hex}.tmp.nc")
    root = netCDF4.Dataset(temporary_nc, "w", format="NETCDF4")
    root.createDimension("month", 12); root.createDimension("lat", 1680); root.createDimension("lon", 4320)
    root.createVariable("month", "i2", ("month",))[:] = np.arange(1, 13)
    root.createVariable("lat", "f8", ("lat",))[:] = lat; root.createVariable("lon", "f8", ("lon",))[:] = lon
    kwargs = dict(zlib=True, complevel=4, shuffle=True, fletcher32=True, chunksizes=(1, 120, 240))
    observed_mean = root.createVariable("modis_observed_barren_dynamic_mean", "f4", ("month", "lat", "lon"), fill_value=np.nan, **kwargs)
    observed_mean[:] = _safe_divide(map_sum, map_count).astype("f4")
    delta_mean = root.createVariable("modis_minus_fixed_0p2", "f4", ("month", "lat", "lon"), fill_value=np.nan, **kwargs)
    delta_mean[:] = np.where(map_count > 0, _safe_divide(map_sum, map_count) - 0.2, np.nan).astype("f4")
    impact = root.createVariable("grid_cell_cv_weighted_delta", "f4", ("month", "lat", "lon"), fill_value=np.nan, **kwargs)
    impact[:] = np.where(map_count > 0, map_cv_delta / 20, np.nan).astype("f4")
    root.product_status = "barren candidate comparison diagnostic; no final decision"
    root.close(); os.replace(temporary_nc, args.diagnostic)

    regional = {}
    for name, values in region.items():
        regional[name] = {
            "annual_month_grid_cell_mean_delta": _safe_divide(values["cv_delta_sum"], values["land_count"]).tolist(),
            "annual_month_barren_cv_weighted_delta": _safe_divide(values["cv_delta_sum"], values["cv_sum"]).tolist(),
        }
    direct = int(provenance[:, 1:3].sum()); fallback = int(provenance[:, 3:7].sum())
    payload = {
        "schema_version": 1,
        "status": "candidate_comparison_scientific_decision_required",
        "definition": "difference is MODIS-observed class-14 barren minus fixed 0.2",
        "observed_barren": {
            "quantiles": quantiles, "dynamic_min": float(np.flatnonzero(histogram)[0] / 1000),
            "dynamic_max": float(np.flatnonzero(histogram)[-1] / 1000), "static_min": static_min, "static_max": static_max,
            "annual_month_mean": mean.tolist(), "annual_month_std": np.sqrt(variance).tolist(),
            "provenance_counts_by_month": provenance.tolist(),
            "direct_fraction": direct / (direct + fallback), "gapfilled_fraction": fallback / (direct + fallback),
        },
        "impact": {
            "annual_month_global_grid_cell_mean_delta": grid_delta.tolist(),
            "annual_month_global_barren_cv_weighted_delta": barren_weighted_delta.tolist(),
            "regional": regional,
        },
        "fixed_0p2_properties": {"seasonal_variability": 0.0, "interannual_variability": 0.0,
                                  "dropper_compatibility": True, "observational_support": False},
        "diagnostic": str(args.diagnostic.resolve()),
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    temporary_json = args.report.with_name(f".{args.report.name}.{uuid4().hex}.tmp")
    temporary_json.write_text(json.dumps(payload, indent=2) + "\n"); os.replace(temporary_json, args.report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
