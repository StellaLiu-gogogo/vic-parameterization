#!/usr/bin/env python3
"""Finalize three crop classes by assigning no-support MODIS crop to rainfed."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from netCDF4 import Dataset


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--year", type=int, required=True)
    parser.add_argument("--audit-root", type=Path, required=True)
    parser.add_argument("--domain", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--summary", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists() or args.summary.exists():
        raise FileExistsError("refusing to overwrite finalized split")
    source_path = args.audit_root / f"MIRCA-OS_v2_candidate_L_crop_split_{args.year}_5min_domain_nogl.nc"
    with Dataset(source_path) as source:
        lat = np.asarray(source["lat"][:]); lon = np.asarray(source["lon"][:])
        split = np.ma.filled(source["crop_fraction"][:], 0).astype(np.float32)
        unallocated = np.ma.filled(source["unallocated_crop_fraction"][:], 0).astype(np.float32)
        support = np.asarray(source["management_support"][:], dtype=np.int8)
        temporal_rule = source.temporal_rule
    split[0] += unallocated
    with Dataset(args.domain) as domain:
        area_ha = np.asarray(domain["area"][:], dtype=np.float64) / 1e4
        active = np.ma.filled(domain["mask"][:], 0) > 0
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with Dataset(args.output, "w", format="NETCDF4") as target:
        target.createDimension("crop_management", 3); target.createDimension("lat", lat.size); target.createDimension("lon", lon.size)
        target.createVariable("crop_management", "i1", ("crop_management",))[:] = (1, 2, 3)
        target.createVariable("lat", "f8", ("lat",))[:] = lat; target.createVariable("lon", "f8", ("lon",))[:] = lon
        compression = {"zlib": True, "complevel": 4, "shuffle": True, "fletcher32": True}
        variable = target.createVariable("crop_fraction", "f4", ("crop_management", "lat", "lon"), fill_value=np.nan, **compression)
        variable[:] = np.where(active, split, np.nan)
        variable.class_names = "rainfed|irrigated_non_paddy|irrigated_paddy"
        target.createVariable("rainfed_fallback_fraction", "f4", ("lat", "lon"), fill_value=np.nan, **compression)[:] = np.where(active, unallocated, np.nan)
        target.createVariable("original_management_support", "i1", ("lat", "lon"), **compression)[:] = support
        target.year = args.year; target.temporal_rule = temporal_rule
        target.fallback_policy = "Candidate-L crop with zero MIRCA support assigned to rainfed"
        target.paddy_policy = "min(raw monthly paddy, official MMCAG max_ir)"
        target.production_status = "three-class area product; vegetation parameter assembly pending"
    areas = [float(np.sum(field[active] * area_ha[active]) / 1e6) for field in split]
    summary = {
        "year": args.year,
        "areas_mha": dict(zip(("rainfed", "irrigated_non_paddy", "irrigated_paddy"), areas)),
        "rainfed_fallback_mha": float(np.sum(unallocated[active] * area_ha[active]) / 1e6),
        "fallback_cells": int(np.sum(active & (unallocated > 0))),
        "output": str(args.output.resolve()),
    }
    args.summary.parent.mkdir(parents=True, exist_ok=True)
    args.summary.write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
