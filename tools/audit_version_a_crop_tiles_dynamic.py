#!/usr/bin/env python3
"""Audit A2 tile identity and crop-area-weighted invariance."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import netCDF4
import numpy as np

PRODUCTS = ("lai", "fcanopy", "albedo")


def read(variable, key) -> np.ndarray:
    return np.ma.asarray(variable[key]).astype("float32").filled(np.nan)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--parent", type=Path, required=True)
    parser.add_argument("--tiles", type=Path, required=True)
    parser.add_argument("--split-pattern", required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    if args.report.exists(): raise FileExistsError("refusing to overwrite A2 QA")
    checks = {}; maxima = {name: 0.0 for name in PRODUCTS}
    with netCDF4.Dataset(args.parent) as parent, netCDF4.Dataset(args.tiles) as tiles:
        checks["class_ids"] = bool(np.array_equal(tiles["crop_tile"][:], [12, 14, 15]))
        checks["coordinates"] = bool(np.array_equal(parent["lat"][:], tiles["lat"][:]) and np.array_equal(parent["lon"][:], tiles["lon"][:]))
        for year_index, year in enumerate(range(2003, 2023)):
            with netCDF4.Dataset(Path(args.split_pattern.format(year=year))) as split:
                cv = read(split["crop_fraction"], slice(None))
            total = np.nansum(cv, axis=0)
            for month in range(12):
                time = year_index * 12 + month
                for product in PRODUCTS:
                    original = read(parent[product], time)
                    children = read(tiles[product], (time, slice(None)))
                    flags = np.asarray(tiles[f"{product}_provenance"][time], dtype="u1")
                    parent_flags = np.asarray(parent[f"{product}_provenance"][time], dtype="u1")
                    checks[f"{product}_tile_identity"] = checks.get(f"{product}_tile_identity", True) and bool(all(np.array_equal(children[i], original, equal_nan=True) for i in range(3)))
                    checks[f"{product}_provenance_identity"] = checks.get(f"{product}_provenance_identity", True) and bool(all(np.array_equal(flags[i], parent_flags) for i in range(3)))
                    active = np.isfinite(original) & (total > 0)
                    weighted = np.nansum(cv * children, axis=0)
                    error = np.abs(weighted[active] - total[active] * original[active])
                    maxima[product] = max(maxima[product], float(np.max(error, initial=0)))
        for product in PRODUCTS:
            checks[f"{product}_weighted_invariance"] = maxima[product] <= 2e-6
    failed = sorted(key for key, value in checks.items() if not value)
    payload = {"schema_version": 1, "status": "pass" if not failed else "fail", "checks": checks, "maximum_area_weighted_absolute_error": maxima, "failed_checks": failed}
    args.report.parent.mkdir(parents=True, exist_ok=True); args.report.write_text(json.dumps(payload, indent=2) + "\n")
    if failed: raise RuntimeError(f"A2 QA failed: {failed}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
