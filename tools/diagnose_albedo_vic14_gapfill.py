#!/usr/bin/env python3
"""Diagnose exclusive direct and same-cell climatology albedo provenance."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from uuid import uuid4

import netCDF4
import numpy as np


CATEGORIES = ("strict_direct", "usable_increment", "same_cell_climatology", "unresolved")


def _read(variable, key) -> np.ndarray:
    return np.ma.asarray(variable[key]).astype("float32").filled(np.nan)


def classify(active: np.ndarray, strict: np.ndarray, usable: np.ndarray,
             climatology: np.ndarray) -> np.ndarray:
    """Return exclusive provenance codes: 0 inactive, 1..4 follow CATEGORIES."""
    if not (active.shape == strict.shape == usable.shape == climatology.shape):
        raise ValueError("all classification inputs must have the same shape")
    result = np.zeros(active.shape, dtype="u1")
    strict_valid = active & np.isfinite(strict)
    usable_valid = active & ~strict_valid & np.isfinite(usable)
    climate_valid = active & ~strict_valid & ~usable_valid & np.isfinite(climatology)
    result[strict_valid] = 1
    result[usable_valid] = 2
    result[climate_valid] = 3
    result[active & (result == 0)] = 4
    return result


def _create_map(path: Path, lat: np.ndarray, lon: np.ndarray) -> netCDF4.Dataset:
    root = netCDF4.Dataset(path, "w", format="NETCDF4")
    root.createDimension("lat", len(lat)); root.createDimension("lon", len(lon))
    root.createVariable("lat", "f8", ("lat",))[:] = lat
    root.createVariable("lon", "f8", ("lon",))[:] = lon
    for name in ("active",) + CATEGORIES:
        variable = root.createVariable(
            f"count_{name}", "u2", ("lat", "lon"), fill_value=np.uint16(65535),
            zlib=True, complevel=4, shuffle=True, fletcher32=True, chunksizes=(120, 240),
        )
        variable.long_name = f"number of active class-months assigned to {name}; 2003-2022"
    root.provenance_codes = "0 inactive; 1 strict direct; 2 usable increment; 3 same-cell same-class calendar-month climatology; 4 unresolved"
    root.product_status = "gap-fill diagnosis only; not a final albedo product"
    return root


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dynamic", type=Path, required=True)
    parser.add_argument("--static", type=Path, required=True)
    parser.add_argument("--cv", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--map", type=Path, required=True)
    parser.add_argument("--lat-block", type=int, default=24)
    args = parser.parse_args()
    if args.report.exists() or args.map.exists():
        raise FileExistsError("refusing to overwrite gap-fill diagnosis")

    totals = np.zeros(4, dtype="i8")
    by_month = np.zeros((4, 12), dtype="i8")
    by_class = np.zeros((4, 14), dtype="i8")
    by_lat = np.zeros((4, 1680), dtype="i8")
    active_total = 0
    token = uuid4().hex
    map_tmp = args.map.with_name(f".{args.map.name}.{token}.tmp.nc")
    output = None
    try:
        with netCDF4.Dataset(args.dynamic) as dynamic, netCDF4.Dataset(args.static) as static, netCDF4.Dataset(args.cv) as cv:
            lat = np.asarray(dynamic["lat"][:]); lon = np.asarray(dynamic["lon"][:])
            args.map.parent.mkdir(parents=True, exist_ok=True)
            output = _create_map(map_tmp, lat, lon)
            for start in range(0, len(lat), args.lat_block):
                stop = min(start + args.lat_block, len(lat))
                map_counts = np.zeros((5, stop - start, len(lon)), dtype="u2")
                climate = _read(static["albedo_wsa_usable"],
                                (slice(None), slice(None), slice(start, stop), slice(None)))
                for year_index in range(20):
                    key = (slice(year_index * 12, year_index * 12 + 12), slice(None), slice(start, stop), slice(None))
                    strict = _read(dynamic["albedo_wsa_strict"], key)
                    usable = _read(dynamic["albedo_wsa_usable"], key)
                    cv_block = _read(cv["Cv"], (year_index, slice(None), slice(start, stop), slice(None)))
                    active = np.broadcast_to(np.isfinite(cv_block)[None] & (cv_block[None] > 0), strict.shape)
                    codes = classify(active, strict, usable, climate)
                    active_total += int(active.sum())
                    map_counts[0] += active.sum(axis=(0, 1), dtype="u2")
                    for category in range(4):
                        selected = codes == category + 1
                        totals[category] += int(selected.sum())
                        by_month[category] += selected.sum(axis=(1, 2, 3))
                        by_class[category] += selected.sum(axis=(0, 2, 3))
                        by_lat[category, start:stop] += selected.sum(axis=(0, 1, 3))
                        map_counts[category + 1] += selected.sum(axis=(0, 1), dtype="u2")
                for index, name in enumerate(("active",) + CATEGORIES):
                    output[f"count_{name}"][start:stop] = map_counts[index]
                output.sync()
            output.close(); output = None
        os.replace(map_tmp, args.map)
        payload = {
            "schema_version": 1,
            "status": "diagnostic_only_scientific_decision_required",
            "categories_are_exclusive": True,
            "active": active_total,
            "counts": {name: int(totals[i]) for i, name in enumerate(CATEGORIES)},
            "fractions_of_active": {name: float(totals[i] / active_total) for i, name in enumerate(CATEGORIES)},
            "by_month": {name: by_month[i].tolist() for i, name in enumerate(CATEGORIES)},
            "by_class": {name: by_class[i].tolist() for i, name in enumerate(CATEGORIES)},
            "by_lat": {name: by_lat[i].tolist() for i, name in enumerate(CATEGORIES)},
            "consistency": {"exclusive_sum_equals_active": int(totals.sum()) == active_total},
            "diagnostic_map": str(args.map.resolve()),
            "inputs": {"dynamic": str(args.dynamic.resolve()), "static": str(args.static.resolve()), "cv": str(args.cv.resolve())},
        }
        args.report.parent.mkdir(parents=True, exist_ok=True)
        report_tmp = args.report.with_name(f".{args.report.name}.{token}.tmp")
        report_tmp.write_text(json.dumps(payload, indent=2) + "\n")
        os.replace(report_tmp, args.report)
        print(json.dumps({"active": active_total, "counts": payload["counts"], "fractions": payload["fractions_of_active"]}))
    except BaseException:
        if output is not None:
            output.close()
        map_tmp.unlink(missing_ok=True)
        raise
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
