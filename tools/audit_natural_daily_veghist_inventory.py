#!/usr/bin/env python3
"""Fast all-year structural inventory for NAT-P daily vegetation histories."""

from __future__ import annotations

import argparse
import calendar
import json
from pathlib import Path

import netCDF4
import numpy as np


def main():
    p = argparse.ArgumentParser(); p.add_argument("--root", type=Path, required=True); p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    report = {"schema_version": 1, "status": "passed", "years": {}, "total_bytes": 0}
    for year in range(1979, 2023):
        path = args.root / f"natural_veghist_barren_fallback_v1_{year}.nc"
        entry = {"path": str(path.resolve()), "exists": path.is_file()}
        if not path.is_file(): report["status"] = "failed"; report["years"][str(year)] = entry; continue
        entry["bytes"] = path.stat().st_size; report["total_bytes"] += entry["bytes"]
        expected_days = 366 if calendar.isleap(year) else 365
        with netCDF4.Dataset(path) as ds:
            entry["dimensions"] = {name: len(dim) for name, dim in ds.dimensions.items()}
            entry["expected_days"] = expected_days
            time = ds["time"][:]
            entry["time_units"] = getattr(ds["time"], "units", None); entry["calendar"] = getattr(ds["time"], "calendar", None)
            entry["time_daily_consecutive"] = bool(len(time) == expected_days and np.array_equal(np.diff(time), np.ones(expected_days - 1)))
            entry["variables"] = {}
            for name in ("lai", "fcanopy", "albedo"):
                var = ds[name]; entry["variables"][name] = {"dimensions": list(var.dimensions), "shape": list(var.shape), "zlib": bool(var.filters().get("zlib", False)), "compression_level": var.filters().get("complevel")}
            ok = entry["dimensions"] == {"time": expected_days, "veg_class": 14, "lat": 1680, "lon": 4320} and entry["time_daily_consecutive"] and all(v["dimensions"] == ["time", "veg_class", "lat", "lon"] and v["zlib"] for v in entry["variables"].values())
            entry["passed"] = ok
            if not ok: report["status"] = "failed"
        report["years"][str(year)] = entry
    report["complete_year_count"] = sum(v.get("passed", False) for v in report["years"].values())
    report["total_gib"] = report["total_bytes"] / 1024**3
    args.output.parent.mkdir(parents=True, exist_ok=True); args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    if report["status"] != "passed": raise SystemExit("daily vegetation-history inventory failed")


if __name__ == "__main__": main()
