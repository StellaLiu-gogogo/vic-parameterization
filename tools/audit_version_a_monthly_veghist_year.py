#!/usr/bin/env python3
"""Audit one yearly Version A monthly vegetation-history file."""

import argparse
import calendar
import json
from pathlib import Path

import netCDF4
import numpy as np


LIMITS = {"lai": (0.0, 20.0), "fcanopy": (0.0, 1.0), "albedo": (0.0, 1.0)}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--static", required=True, type=Path)
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--row-block", type=int, default=32)
    args = parser.parse_args()
    if args.report.exists():
        raise FileExistsError(f"refusing to overwrite {args.report}")
    checks = {}
    statistics = {}
    with netCDF4.Dataset(args.input) as src, netCDF4.Dataset(args.static) as static:
        checks["dimensions"] = {name: len(src.dimensions[name]) for name in ("time", "veg_class", "lat", "lon")}
        checks["dimension_contract"] = checks["dimensions"] == {"time": 12, "veg_class": 16, "lat": 1680, "lon": 4320}
        checks["class_axis"] = np.array_equal(np.asarray(src["veg_class"][:]), np.arange(1, 17))
        year = int(src.year)
        expected_time = np.cumsum(
            [0] + [calendar.monthrange(year, month)[1] for month in range(1, 12)]
        ).astype(float)
        checks["time_axis"] = np.array_equal(np.asarray(src["time"][:]), expected_time)
        nlat = len(src.dimensions["lat"])
        for name, (lower, upper) in LIMITS.items():
            active_missing = inactive_finite = out_of_range = finite = 0
            minimum, maximum = np.inf, -np.inf
            for cls in range(16):
                for start in range(0, nlat, args.row_block):
                    rows = slice(start, min(start + args.row_block, nlat))
                    active = np.asarray(static["Cv"][cls, rows, :]) > 0
                    values = np.ma.filled(src[name][:, cls, rows, :], np.nan)
                    finite_mask = np.isfinite(values)
                    active3 = np.broadcast_to(active, values.shape)
                    active_missing += int((active3 & ~finite_mask).sum())
                    inactive_finite += int((~active3 & finite_mask).sum())
                    valid = values[finite_mask]
                    if valid.size:
                        finite += int(valid.size)
                        minimum = min(minimum, float(valid.min()))
                        maximum = max(maximum, float(valid.max()))
                        out_of_range += int(((valid < lower) | (valid > upper)).sum())
            statistics[name] = {"finite": finite, "minimum": minimum, "maximum": maximum, "active_missing": active_missing, "inactive_finite": inactive_finite, "out_of_range": out_of_range}
        checks["all_active_finite"] = all(item["active_missing"] == 0 for item in statistics.values())
        checks["all_inactive_fill"] = all(item["inactive_finite"] == 0 for item in statistics.values())
        checks["ranges"] = all(item["out_of_range"] == 0 for item in statistics.values())
    passed = all(value for key, value in checks.items() if key != "dimensions")
    payload = {"schema_version": 1, "status": "pass" if passed else "fail", "input": str(args.input.resolve()), "checks": checks, "statistics": statistics}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(payload, indent=2) + "\n")
    print(json.dumps(payload, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
