#!/usr/bin/env python3
"""Split annual Candidate-L v2 crop area into three management classes."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from netCDF4 import Dataset

from vic_parameter.human_impact.reconcile import interpolate_snapshots


YEARS = (2000, 2005, 2010, 2015, 2020)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--year", type=int, required=True)
    parser.add_argument("--candidate-root", type=Path, required=True)
    parser.add_argument("--snapshot-root", type=Path, required=True)
    parser.add_argument("--domain", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--summary", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists() or args.summary.exists():
        raise FileExistsError("refusing to overwrite annual split output")
    component_snapshots = {name: {} for name in ("rf", "nonpaddy", "paddy")}
    for year in YEARS:
        path = args.snapshot_root / f"MIRCA-OS_v2_crop_split_ratios_{year}_5min_domain_nogl.nc"
        with Dataset(path) as source:
            fractions = np.ma.filled(source["management_fraction"][:], np.nan)
            raw_paddy = np.asarray(source["constrained_paddy_ha"][:])
        ratio_path = path.parent.parent / "management_ratios_v2" / f"MIRCA-OS_management_ratios_{year}_5min_domain_nogl.nc"
        with Dataset(ratio_path) as source:
            ir = np.asarray(source["mirca_max_ir_ha"][:])
            rf = np.asarray(source["mirca_max_rf_ha"][:])
        component_snapshots["rf"][year] = rf
        component_snapshots["paddy"][year] = raw_paddy
        component_snapshots["nonpaddy"][year] = ir - raw_paddy
    interpolated = {}
    rules = set()
    for name, snapshots in component_snapshots.items():
        interpolated[name], rule = interpolate_snapshots(args.year, snapshots, YEARS)
        rules.add(rule)
    if len(rules) != 1:
        raise AssertionError("component temporal rules differ")
    management_total = sum(interpolated.values())
    support = management_total > 0
    composition = np.zeros((3,) + support.shape, dtype=np.float32)
    for index, name in enumerate(("rf", "nonpaddy", "paddy")):
        np.divide(interpolated[name], management_total, out=composition[index], where=support)
    candidate = args.candidate_root / f"MODIS_MIRCA_v2_candidate_L_{args.year}_VIC14_domain_nogl.nc"
    with Dataset(candidate) as source:
        lat = np.asarray(source["lat"][:])
        lon = np.asarray(source["lon"][:])
        crop = np.asarray(source["Cv"][11], dtype=np.float32)
    split = composition * np.nan_to_num(crop, nan=0.0)
    unallocated = np.where(np.isfinite(crop) & ~support, crop, 0).astype(np.float32)
    with Dataset(args.domain) as domain:
        area_ha = np.asarray(domain["area"][:], dtype=np.float64) / 1e4
        active = np.ma.filled(domain["mask"][:], 0) > 0
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with Dataset(args.output, "w", format="NETCDF4") as target:
        target.createDimension("crop_management", 3)
        target.createDimension("lat", lat.size)
        target.createDimension("lon", lon.size)
        target.createVariable("crop_management", "i1", ("crop_management",))[:] = (1, 2, 3)
        target.createVariable("lat", "f8", ("lat",))[:] = lat
        target.createVariable("lon", "f8", ("lon",))[:] = lon
        compression = {"zlib": True, "complevel": 4, "shuffle": True, "fletcher32": True}
        variable = target.createVariable("crop_fraction", "f4", ("crop_management", "lat", "lon"), fill_value=np.nan, **compression)
        variable[:] = np.where(active, split, np.nan)
        variable.class_names = "rainfed|irrigated_non_paddy|irrigated_paddy"
        target.createVariable("unallocated_crop_fraction", "f4", ("lat", "lon"), fill_value=np.nan, **compression)[:] = np.where(active, unallocated, np.nan)
        target.createVariable("management_support", "i1", ("lat", "lon"), **compression)[:] = support
        target.year = args.year
        target.temporal_rule = rules.pop()
        target.zero_support_policy = "retain as unallocated_crop; no fallback guessed"
        target.paddy_constraint = "min(raw monthly paddy, official MMCAG max_ir)"
    closure = split.sum(axis=0) + unallocated
    valid = active & np.isfinite(crop)
    summary = {
        "year": args.year,
        "output": str(args.output.resolve()),
        "areas_mha": {
            "rainfed": float(np.sum(split[0][active] * area_ha[active]) / 1e6),
            "irrigated_non_paddy": float(np.sum(split[1][active] * area_ha[active]) / 1e6),
            "irrigated_paddy": float(np.sum(split[2][active] * area_ha[active]) / 1e6),
            "unallocated": float(np.sum(unallocated[active] * area_ha[active]) / 1e6),
        },
        "unallocated_cells": int(np.sum(active & (unallocated > 0))),
        "maximum_crop_split_closure_error": float(np.max(np.abs(closure[valid] - crop[valid]))),
    }
    args.summary.parent.mkdir(parents=True, exist_ok=True)
    args.summary.write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
