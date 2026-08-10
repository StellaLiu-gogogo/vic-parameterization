#!/usr/bin/env python3
"""Audit VIC-14 direct-observation albedo candidates without loading them whole."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from uuid import uuid4

import netCDF4
import numpy as np


TIERS = ("strict", "usable")
ALBEDO_MIN = 0.0
ALBEDO_MAX = 1.0


def _read(variable, key) -> np.ndarray:
    return np.ma.asarray(variable[key]).astype("float32").filled(np.nan)


def _encoding(variable) -> dict:
    filters = variable.filters()
    return {
        "zlib": bool(filters.get("zlib")),
        "complevel": int(filters.get("complevel", 0)),
        "shuffle": bool(filters.get("shuffle")),
        "fletcher32": bool(filters.get("fletcher32")),
        "chunking": list(variable.chunking()),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dynamic", type=Path, required=True)
    parser.add_argument("--static", type=Path, required=True)
    parser.add_argument("--cv", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--lat-block", type=int, default=24)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"refusing to overwrite {args.output}")

    checks: dict[str, bool] = {}
    coverage = {
        tier: {
            "direct": 0,
            "active": 0,
            "by_month_direct": np.zeros(12, dtype="i8"),
            "by_month_active": np.zeros(12, dtype="i8"),
            "by_class_direct": np.zeros(14, dtype="i8"),
            "by_class_active": np.zeros(14, dtype="i8"),
            "by_lat_direct": np.zeros(1680, dtype="i8"),
            "by_lat_active": np.zeros(1680, dtype="i8"),
        } for tier in TIERS
    }
    usable_increment = np.zeros((12, 14), dtype="i8")
    extrema = {tier: {"min": np.inf, "max": -np.inf} for tier in TIERS}
    strict_not_usable = 0
    inactive_direct = {tier: 0 for tier in TIERS}
    class11_direct = {tier: 0 for tier in TIERS}
    class11_support = {tier: 0 for tier in TIERS}

    with netCDF4.Dataset(args.dynamic) as dynamic, netCDF4.Dataset(args.static) as static, netCDF4.Dataset(args.cv) as cv:
        checks["dynamic_dimensions"] = {k: len(v) for k, v in dynamic.dimensions.items()} == {
            "time": 240, "veg_class": 14, "lat": 1680, "lon": 4320,
        }
        checks["static_dimensions"] = {k: len(v) for k, v in static.dimensions.items()} == {
            "month": 12, "veg_class": 14, "lat": 1680, "lon": 4320,
        }
        checks["veg_class_1_to_14"] = np.array_equal(dynamic["veg_class"][:], np.arange(1, 15))
        checks["time_0_to_239"] = np.array_equal(dynamic["time"][:], np.arange(240))
        checks["month_1_to_12"] = np.array_equal(static["month"][:], np.arange(1, 13))
        checks["coordinates_match_static"] = (
            np.array_equal(dynamic["lat"][:], static["lat"][:])
            and np.array_equal(dynamic["lon"][:], static["lon"][:])
        )
        checks["coordinates_match_cv"] = (
            np.array_equal(dynamic["lat"][:], cv["lat"][:])
            and np.array_equal(dynamic["lon"][:], cv["lon"][:])
        )
        checks["latitude_increasing"] = bool(np.all(np.diff(dynamic["lat"][:]) > 0))
        checks["longitude_increasing"] = bool(np.all(np.diff(dynamic["lon"][:]) > 0))
        checks["cv_years_2003_2022"] = np.array_equal(cv["year"][:], np.arange(2003, 2023))

        encoding = {}
        for product_name, root in (("dynamic", dynamic), ("static", static)):
            encoding[product_name] = {}
            for tier in TIERS:
                variable = root[f"albedo_wsa_{tier}"]
                encoding[product_name][tier] = _encoding(variable)
                item = encoding[product_name][tier]
                checks[f"{product_name}_{tier}_encoding"] = (
                    item["zlib"] and item["complevel"] == 4
                    and item["shuffle"] and item["fletcher32"]
                )

        for year_index in range(20):
            time_slice = slice(year_index * 12, year_index * 12 + 12)
            for start in range(0, 1680, args.lat_block):
                stop = min(start + args.lat_block, 1680)
                cv_block = _read(cv["Cv"], (year_index, slice(None), slice(start, stop), slice(None)))
                active = np.isfinite(cv_block) & (cv_block > 0)
                active12 = np.broadcast_to(active, (12,) + active.shape)
                values = {}
                valid = {}
                for tier in TIERS:
                    values[tier] = _read(dynamic[f"albedo_wsa_{tier}"],
                                         (time_slice, slice(None), slice(start, stop), slice(None)))
                    support = _read(dynamic[f"weighted_subcell_days_{tier}"],
                                    (time_slice, slice(None), slice(start, stop), slice(None)))
                    valid[tier] = np.isfinite(values[tier])
                    support_valid = np.isfinite(support) & (support > 0)
                    inactive_direct[tier] += int((valid[tier] & ~active12).sum())
                    class11_direct[tier] += int(valid[tier][:, 10].sum())
                    class11_support[tier] += int(support_valid[:, 10].sum())
                    selected = values[tier][valid[tier]]
                    if selected.size:
                        extrema[tier]["min"] = min(extrema[tier]["min"], float(selected.min()))
                        extrema[tier]["max"] = max(extrema[tier]["max"], float(selected.max()))
                    record = coverage[tier]
                    record["direct"] += int(valid[tier].sum())
                    record["active"] += int(active12.sum())
                    record["by_month_direct"] += valid[tier].sum(axis=(1, 2, 3))
                    record["by_month_active"] += active12.sum(axis=(1, 2, 3))
                    record["by_class_direct"] += valid[tier].sum(axis=(0, 2, 3))
                    record["by_class_active"] += active12.sum(axis=(0, 2, 3))
                    record["by_lat_direct"][start:stop] += valid[tier].sum(axis=(0, 1, 3))
                    record["by_lat_active"][start:stop] += active12.sum(axis=(0, 1, 3))
                    checks[f"{tier}_support_matches_field"] = checks.get(
                        f"{tier}_support_matches_field", True
                    ) and bool(np.array_equal(valid[tier], support_valid))
                strict_not_usable += int((valid["strict"] & ~valid["usable"]).sum())
                usable_increment += (valid["usable"] & ~valid["strict"]).sum(axis=(0, 2, 3))

        static_extrema = {}
        static_class11 = {}
        for tier in TIERS:
            static_extrema[tier] = {"min": np.inf, "max": -np.inf}
            static_class11[tier] = 0
            for start in range(0, 1680, args.lat_block):
                stop = min(start + args.lat_block, 1680)
                field = _read(static[f"albedo_wsa_{tier}"],
                              (slice(None), slice(None), slice(start, stop), slice(None)))
                support = _read(static[f"weighted_subcell_days_{tier}"],
                                (slice(None), slice(None), slice(start, stop), slice(None)))
                valid = np.isfinite(field)
                support_valid = np.isfinite(support) & (support > 0)
                checks[f"static_{tier}_support_matches_field"] = checks.get(
                    f"static_{tier}_support_matches_field", True
                ) and bool(np.array_equal(valid, support_valid))
                static_class11[tier] += int(valid[:, 10].sum() + support_valid[:, 10].sum())
                selected = field[valid]
                if selected.size:
                    static_extrema[tier]["min"] = min(static_extrema[tier]["min"], float(selected.min()))
                    static_extrema[tier]["max"] = max(static_extrema[tier]["max"], float(selected.max()))

    checks["strict_is_subset_of_usable"] = strict_not_usable == 0
    checks["inactive_cells_are_fill"] = all(value == 0 for value in inactive_direct.values())
    checks["dynamic_class11_empty"] = all(value == 0 for value in class11_direct.values()) and all(
        value == 0 for value in class11_support.values()
    )
    checks["static_class11_empty"] = all(value == 0 for value in static_class11.values())
    checks["dynamic_physical_range"] = all(
        ALBEDO_MIN <= item["min"] <= item["max"] <= ALBEDO_MAX for item in extrema.values()
    )
    checks["static_physical_range"] = all(
        ALBEDO_MIN <= item["min"] <= item["max"] <= ALBEDO_MAX for item in static_extrema.values()
    )

    serial_coverage = {}
    for tier, record in coverage.items():
        serial_coverage[tier] = {
            "direct": record["direct"],
            "active": record["active"],
            "fraction": record["direct"] / record["active"],
            "by_month_direct": record["by_month_direct"].tolist(),
            "by_month_active": record["by_month_active"].tolist(),
            "by_class_direct": record["by_class_direct"].tolist(),
            "by_class_active": record["by_class_active"].tolist(),
            "by_lat_direct": record["by_lat_direct"].tolist(),
            "by_lat_active": record["by_lat_active"].tolist(),
        }
    payload = {
        "schema_version": 1,
        "status": "pass" if all(checks.values()) else "fail",
        "checks": checks,
        "coverage": serial_coverage,
        "usable_increment_over_strict_by_month_class": usable_increment.tolist(),
        "strict_not_usable": strict_not_usable,
        "inactive_direct": inactive_direct,
        "dynamic_class11_direct": class11_direct,
        "dynamic_class11_support": class11_support,
        "static_class11_field_or_support": static_class11,
        "dynamic_extrema": extrema,
        "static_extrema": static_extrema,
        "encoding": encoding,
        "inputs": {"dynamic": str(args.dynamic.resolve()), "static": str(args.static.resolve()), "cv": str(args.cv.resolve())},
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_name(f".{args.output.name}.{uuid4().hex}.tmp")
    temporary.write_text(json.dumps(payload, indent=2) + "\n")
    os.replace(temporary, args.output)
    print(json.dumps({"status": payload["status"], "failed_checks": [k for k, v in checks.items() if not v]}))
    return 0 if payload["status"] == "pass" else 2


if __name__ == "__main__":
    raise SystemExit(main())
