#!/usr/bin/env python3
"""Verify fixed climatological natural fallback across annual Cv16 files."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import netCDF4
import numpy as np

NATURAL_INDICES = [*range(11), 12, 15]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pattern", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"refusing to overwrite {args.output}")
    paths = [Path(args.pattern.format(year=year)) for year in range(2003, 2023)]
    if missing := [str(path) for path in paths if not path.exists()]:
        raise FileNotFoundError(missing)
    with netCDF4.Dataset(paths[0]) as source:
        flag = np.ma.filled(source["domain_reconciliation_flag"][:], 255)
        persistent = (flag == 2) | (flag == 3)
        base = np.ma.filled(source["Cv"][:], 0)[:, persistent]
        base_distance = np.ma.filled(source["natural_donor_distance_km"][:], np.nan)[persistent]
    base_natural = base[NATURAL_INDICES]
    base_sum = base_natural.sum(axis=0)
    max_composition_change = 0.0
    max_distance_change = 0.0
    max_closure_error = 0.0
    comparisons = 0
    full_crop_cell_years = 0
    annual = []
    for year, path in zip(range(2003, 2023), paths, strict=True):
        with netCDF4.Dataset(path) as source:
            cv = np.ma.filled(source["Cv"][:], np.nan)
            current_flag = np.ma.filled(source["domain_reconciliation_flag"][:], 255)
            current_distance = np.ma.filled(source["natural_donor_distance_km"][:], np.nan)[persistent]
        if not np.array_equal((current_flag == 2) | (current_flag == 3), persistent):
            raise RuntimeError(f"{year}: persistent fallback mask changed")
        active = current_flag != 255
        closure_error = float(np.max(np.abs(np.sum(cv[:, active], axis=0) - 1.0)))
        max_closure_error = max(max_closure_error, closure_error)
        current = np.nan_to_num(cv[:, persistent], nan=0.0)
        current_natural = current[NATURAL_INDICES]
        current_sum = current_natural.sum(axis=0)
        valid = (base_sum > 1e-8) & (current_sum > 1e-8)
        if valid.any():
            difference = np.abs(
                current_natural[:, valid] / current_sum[valid]
                - base_natural[:, valid] / base_sum[valid]
            )
            max_composition_change = max(max_composition_change, float(difference.max()))
        comparisons += int(valid.sum())
        full_crop = int((current_sum <= 1e-8).sum())
        full_crop_cell_years += full_crop
        distance_change = float(np.nanmax(np.abs(current_distance - base_distance)))
        max_distance_change = max(max_distance_change, distance_change)
        annual.append({"year": year, "closure_error": closure_error, "full_crop_persistent_cells": full_crop})
    tolerance = 3e-7
    if max_closure_error > tolerance or max_composition_change > tolerance or max_distance_change > tolerance:
        raise RuntimeError("v4 climatological fallback invariance QA failed")
    payload = {
        "schema_version": 1,
        "status": "pass",
        "persistent_fallback_cells": int(persistent.sum()),
        "normalized_natural_composition_comparisons": comparisons,
        "full_crop_persistent_cell_years": full_crop_cell_years,
        "maximum_normalized_natural_composition_change": max_composition_change,
        "maximum_donor_distance_change_km": max_distance_change,
        "maximum_independent_cv_closure_error": max_closure_error,
        "annual": annual,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
