#!/usr/bin/env python3
"""Full numerical audit of both VIC-14 gap-filled albedo candidates."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from uuid import uuid4

import netCDF4
import numpy as np


def _read(variable, key) -> np.ndarray:
    return np.ma.asarray(variable[key]).astype("float32").filled(np.nan)


def _same(a: np.ndarray, b: np.ndarray) -> bool:
    return bool(np.array_equal(np.isnan(a), np.isnan(b)) and np.array_equal(a[np.isfinite(a)], b[np.isfinite(b)]))


def _encoding_ok(variable) -> bool:
    filters = variable.filters()
    return bool(filters.get("zlib") and filters.get("complevel") == 4 and filters.get("shuffle") and filters.get("fletcher32"))


def main() -> int:
    parser = argparse.ArgumentParser()
    for name in ("direct_dynamic", "observed_dynamic", "observed_static", "fixed_dynamic", "fixed_static", "cv"):
        parser.add_argument(f"--{name.replace('_', '-')}", dest=name, type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--lat-block", type=int, default=24)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"refusing to overwrite {args.output}")

    checks: dict[str, bool] = {}
    counts = {"observed_dynamic_provenance": np.zeros(8, dtype="i8"),
              "fixed_dynamic_provenance": np.zeros(8, dtype="i8"),
              "observed_static_provenance": np.zeros(8, dtype="i8"),
              "fixed_static_provenance": np.zeros(8, dtype="i8")}
    extrema = {"observed_dynamic": [np.inf, -np.inf], "fixed_dynamic": [np.inf, -np.inf],
               "observed_static": [np.inf, -np.inf], "fixed_static": [np.inf, -np.inf]}
    paths = (args.observed_dynamic, args.observed_static, args.fixed_dynamic, args.fixed_static)
    with netCDF4.Dataset(args.direct_dynamic) as direct, netCDF4.Dataset(args.observed_dynamic) as od, \
            netCDF4.Dataset(args.observed_static) as os_, netCDF4.Dataset(args.fixed_dynamic) as fd, \
            netCDF4.Dataset(args.fixed_static) as fs, netCDF4.Dataset(args.cv) as cv:
        roots = {"observed_dynamic": od, "observed_static": os_, "fixed_dynamic": fd, "fixed_static": fs}
        expected_dynamic = {"time": 240, "veg_class": 14, "lat": 1680, "lon": 4320}
        expected_static = {"month": 12, "veg_class": 14, "lat": 1680, "lon": 4320}
        for name, root in roots.items():
            expected = expected_dynamic if "dynamic" in name else expected_static
            checks[f"{name}_dimensions"] = {key: len(value) for key, value in root.dimensions.items()} == expected
            checks[f"{name}_coordinates"] = (
                np.array_equal(root["lat"][:], direct["lat"][:])
                and np.array_equal(root["lon"][:], direct["lon"][:])
                and np.array_equal(root["veg_class"][:], np.arange(1, 15))
            )
            checks[f"{name}_encoding"] = all(_encoding_ok(root[var]) for var in
                                                       ("albedo", "source_weighted_subcell_days", "albedo_provenance"))
        checks["dynamic_time"] = np.array_equal(od["time"][:], np.arange(240)) and np.array_equal(fd["time"][:], np.arange(240))
        checks["static_month"] = np.array_equal(os_["month"][:], np.arange(1, 13)) and np.array_equal(fs["month"][:], np.arange(1, 13))

        union = np.zeros((14, 1680, 4320), dtype=bool)
        for year in range(20):
            for start in range(0, 1680, args.lat_block):
                stop = min(start + args.lat_block, 1680)
                cv_block = _read(cv["Cv"], (year, slice(None), slice(start, stop), slice(None)))
                union[:, start:stop] |= np.isfinite(cv_block) & (cv_block > 0)
                active = np.broadcast_to((np.isfinite(cv_block) & (cv_block > 0))[None], (12,) + cv_block.shape)
                key = (slice(year * 12, year * 12 + 12), slice(None), slice(start, stop), slice(None))
                strict = _read(direct["albedo_wsa_strict"], key)
                usable = _read(direct["albedo_wsa_usable"], key)
                static_key = (slice(None), slice(None), slice(start, stop), slice(None))
                static_observed = _read(os_["albedo"], static_key)
                for prefix, root in (("observed", od), ("fixed", fd)):
                    field = _read(root["albedo"], key)
                    support = _read(root["source_weighted_subcell_days"], key)
                    provenance = np.asarray(root["albedo_provenance"][key], dtype="u1")
                    valid = np.isfinite(field)
                    checks[f"{prefix}_dynamic_active_complete"] = checks.get(f"{prefix}_dynamic_active_complete", True) and bool(np.array_equal(valid, active))
                    checks[f"{prefix}_dynamic_provenance_activity"] = checks.get(f"{prefix}_dynamic_provenance_activity", True) and bool(
                        np.all(provenance[active] > 0) and np.all(provenance[~active] == 0))
                    values = field[valid]
                    if values.size:
                        extrema[f"{prefix}_dynamic"][0] = min(extrema[f"{prefix}_dynamic"][0], float(values.min()))
                        extrema[f"{prefix}_dynamic"][1] = max(extrema[f"{prefix}_dynamic"][1], float(values.max()))
                    counts[f"{prefix}_dynamic_provenance"] += np.bincount(provenance[active], minlength=8)
                    if prefix == "observed":
                        strict_cells = provenance == 1; usable_cells = provenance == 2
                        checks["strict_values_preserved"] = checks.get("strict_values_preserved", True) and _same(field[strict_cells], strict[strict_cells])
                        checks["usable_values_preserved"] = checks.get("usable_values_preserved", True) and _same(field[usable_cells], usable[usable_cells])
                        fallback = provenance >= 3
                        expected = np.broadcast_to(static_observed, field.shape)
                        checks["dynamic_fallback_matches_static"] = checks.get("dynamic_fallback_matches_static", True) and _same(
                            field[fallback], expected[fallback])
                        checks["observed_support_positive"] = checks.get("observed_support_positive", True) and bool(np.all(support[active] > 0))
                    else:
                        barren = np.broadcast_to(np.arange(14)[None, :, None, None] == 13, field.shape) & active
                        checks["fixed_dynamic_barren_0p2"] = checks.get("fixed_dynamic_barren_0p2", True) and bool(
                            np.all(field[barren] == np.float32(0.2)) and np.all(provenance[barren] == 7) and np.all(~np.isfinite(support[barren])))
                observed_field = _read(od["albedo"], key); fixed_field = _read(fd["albedo"], key)
                observed_prov = np.asarray(od["albedo_provenance"][key], dtype="u1")
                fixed_prov = np.asarray(fd["albedo_provenance"][key], dtype="u1")
                non_barren = np.broadcast_to(np.arange(14)[None, :, None, None] != 13, observed_field.shape)
                checks["dynamic_variants_identical_outside_barren"] = checks.get("dynamic_variants_identical_outside_barren", True) and (
                    _same(observed_field[non_barren], fixed_field[non_barren])
                    and np.array_equal(observed_prov[non_barren], fixed_prov[non_barren]))

        for start in range(0, 1680, args.lat_block):
            stop = min(start + args.lat_block, 1680)
            active = np.broadcast_to(union[:, start:stop][None], (12, 14, stop - start, 4320))
            key = (slice(None), slice(None), slice(start, stop), slice(None))
            for prefix, root in (("observed", os_), ("fixed", fs)):
                field = _read(root["albedo"], key)
                support = _read(root["source_weighted_subcell_days"], key)
                provenance = np.asarray(root["albedo_provenance"][key], dtype="u1")
                valid = np.isfinite(field)
                checks[f"{prefix}_static_active_complete"] = checks.get(f"{prefix}_static_active_complete", True) and bool(np.array_equal(valid, active))
                checks[f"{prefix}_static_provenance_activity"] = checks.get(f"{prefix}_static_provenance_activity", True) and bool(
                    np.all(provenance[active] > 0) and np.all(provenance[~active] == 0))
                values = field[valid]
                if values.size:
                    extrema[f"{prefix}_static"][0] = min(extrema[f"{prefix}_static"][0], float(values.min()))
                    extrema[f"{prefix}_static"][1] = max(extrema[f"{prefix}_static"][1], float(values.max()))
                counts[f"{prefix}_static_provenance"] += np.bincount(provenance[active], minlength=8)
                if prefix == "observed":
                    checks["observed_static_support_positive"] = checks.get("observed_static_support_positive", True) and bool(np.all(support[active] > 0))
                else:
                    barren = np.broadcast_to(np.arange(14)[None, :, None, None] == 13, field.shape) & active
                    checks["fixed_static_barren_0p2"] = checks.get("fixed_static_barren_0p2", True) and bool(
                        np.all(field[barren] == np.float32(0.2)) and np.all(provenance[barren] == 7) and np.all(~np.isfinite(support[barren])))
            of = _read(os_["albedo"], key); ff = _read(fs["albedo"], key)
            op = np.asarray(os_["albedo_provenance"][key], dtype="u1"); fp = np.asarray(fs["albedo_provenance"][key], dtype="u1")
            non_barren = np.broadcast_to(np.arange(14)[None, :, None, None] != 13, of.shape)
            checks["static_variants_identical_outside_barren"] = checks.get("static_variants_identical_outside_barren", True) and (
                _same(of[non_barren], ff[non_barren]) and np.array_equal(op[non_barren], fp[non_barren]))
        checks["class11_empty"] = not union[10].any()

    checks["physical_range"] = all(0 <= value[0] <= value[1] <= 1 for value in extrema.values())
    payload = {
        "schema_version": 1,
        "status": "pass" if all(checks.values()) else "fail",
        "checks": checks,
        "failed_checks": [key for key, value in checks.items() if not value],
        "provenance_counts": {key: value.tolist() for key, value in counts.items()},
        "extrema": extrema,
        "inputs": [str(path.resolve()) for path in paths],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_name(f".{args.output.name}.{uuid4().hex}.tmp")
    temporary.write_text(json.dumps(payload, indent=2) + "\n"); os.replace(temporary, args.output)
    print(json.dumps({"status": payload["status"], "failed_checks": payload["failed_checks"]}))
    return 0 if payload["status"] == "pass" else 2


if __name__ == "__main__":
    raise SystemExit(main())
