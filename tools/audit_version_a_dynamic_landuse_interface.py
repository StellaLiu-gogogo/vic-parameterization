#!/usr/bin/env python3
"""Audit annual Cv16 files for dynamic land-use forcing preallocation."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import netCDF4
import numpy as np


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pattern", required=True)
    parser.add_argument("--first-year", type=int, default=2003)
    parser.add_argument("--last-year", type=int, default=2022)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--y-chunk", type=int, default=120)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"refusing to overwrite {args.output}")
    years = list(range(args.first_year, args.last_year + 1))
    paths = [Path(args.pattern.format(year=year)) for year in years]
    if missing := [str(path) for path in paths if not path.exists()]:
        raise FileNotFoundError(f"missing Cv16 files: {missing}")

    annual = {year: [0] * 16 for year in years}
    union_counts = np.zeros(16, dtype=np.int64)
    future_counts = np.zeros(16, dtype=np.int64)
    future_cell_count = 0
    with netCDF4.Dataset(paths[0]) as reference:
        nlat = len(reference.dimensions["lat"])
        nlon = len(reference.dimensions["lon"])
        classes = np.asarray(reference["veg_class"][:], dtype=int)
    if not np.array_equal(classes, np.arange(1, 17)):
        raise ValueError("expected one-based Version-A classes 1..16")

    handles = [netCDF4.Dataset(path) for path in paths]
    try:
        for start in range(0, nlat, args.y_chunk):
            stop = min(start + args.y_chunk, nlat)
            union = np.zeros((16, stop - start, nlon), dtype=bool)
            first = None
            for year, dataset in zip(years, handles, strict=True):
                if not np.array_equal(dataset["veg_class"][:], classes):
                    raise ValueError(f"class mismatch in year {year}")
                active = np.ma.filled(dataset["Cv"][:, start:stop, :], 0) > 0
                if first is None:
                    first = active.copy()
                union |= active
                counts = active.sum(axis=(1, 2))
                annual[year] = [old + int(add) for old, add in zip(annual[year], counts, strict=True)]
            future = union & ~first
            union_counts += union.sum(axis=(1, 2))
            future_counts += future.sum(axis=(1, 2))
            future_cell_count += int(np.any(future, axis=0).sum())
    finally:
        for handle in handles:
            handle.close()

    payload = {
        "schema_version": 1,
        "status": "pass",
        "source_pattern": str(Path(args.pattern).resolve()) if not args.pattern.startswith("/") else args.pattern,
        "years": [args.first_year, args.last_year],
        "classes": classes.tolist(),
        "union_positive_cells_by_class": union_counts.tolist(),
        "positive_after_first_year_but_not_first_year_by_class": future_counts.tolist(),
        "cells_requiring_future_class_preallocation": future_cell_count,
        "annual_positive_cells_by_class": [
            {"year": year, "counts": annual[year]} for year in years
        ],
        "interface_decision": {
            "parameter_bundle": "allocate every class positive in any 2003-2022 annual Cv file",
            "landuse_forcing": "one coverage record per yearly file; PLUGIN_FORCE_TYPE CV coverage YEAR prefix",
            "canopy_forcing": "LAI, FCANOPY and ALBEDO supplied separately through FROM_VEGHIST",
        },
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
