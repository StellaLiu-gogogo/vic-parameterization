#!/usr/bin/env python3
"""Audit yearly daily vegetation histories against monthly source products."""

from __future__ import annotations

import argparse
import calendar
import json
import os
from pathlib import Path
from uuid import uuid4

import netCDF4
import numpy as np


VARIABLES = ("lai", "fcanopy", "albedo")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--dynamic-cv", type=Path, required=True)
    p.add_argument("--static-cv", type=Path, required=True)
    p.add_argument("--vegetation-root", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--years", nargs="+", type=int, default=[1979, 1980, 2002, 2003, 2012, 2020, 2022])
    args = p.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    result = {"schema_version": 1, "status": "passed", "sample_years": args.years, "years": {}}
    with netCDF4.Dataset(args.dynamic_cv) as dynamic_cv, netCDF4.Dataset(args.static_cv) as static_cv:
        for year in args.years:
            cv = static_cv if year < 2003 else dynamic_cv
            key = slice(None) if year < 2003 else year - 2003
            flag = np.asarray(cv["cv_barren_fallback_flag"][key]) == 1
            locations = np.argwhere(flag)
            locations = locations[np.linspace(0, len(locations) - 1, min(64, len(locations)), dtype=int)]
            path = args.root / f"natural_veghist_barren_fallback_v1_{year}.nc"
            yearly = {"fallback_cells": int(flag.sum()), "variables": {}}
            with netCDF4.Dataset(path) as daily:
                for name in VARIABLES:
                    expected_bare = {"lai": 0.0, "fcanopy": 0.0, "albedo": 0.2}[name]
                    fallback_error = 0.0
                    for row, col in locations:
                        values = np.ma.filled(daily[name][:, 13, row, col], np.nan)
                        fallback_error = max(fallback_error, float(np.nanmax(np.abs(values - expected_bare))))
                    source_path = args.vegetation_root / (
                        f"{name}_VIC14_static_climatology_2003_2022_domain_nogl.nc"
                        if year < 2003 else
                        f"{name}_VIC14_dynamic_monthly_2003_2022_domain_nogl.nc"
                    )
                    source_error = 0.0
                    within_error = 0.0
                    with netCDF4.Dataset(source_path) as source:
                        day = 0
                        for month in range(12):
                            source_index = month if year < 2003 else (year - 2003) * 12 + month
                            end = day + calendar.monthrange(year, month + 1)[1] - 1
                            for row in range(0, 1680, 240):
                                for col in range(0, 4320, 480):
                                    first = np.ma.filled(daily[name][day, :, row, col], np.nan)
                                    last = np.ma.filled(daily[name][end, :, row, col], np.nan)
                                    monthly = np.ma.filled(source[name][source_index, :, row, col], np.nan)
                                    if flag[row, col]:
                                        monthly[13] = expected_bare
                                    valid = np.isfinite(first) & np.isfinite(monthly)
                                    if valid.any():
                                        source_error = max(source_error, float(np.max(np.abs(first[valid] - monthly[valid]))))
                                    valid = np.isfinite(first) & np.isfinite(last)
                                    if valid.any():
                                        within_error = max(within_error, float(np.max(np.abs(first[valid] - last[valid]))))
                            day = end + 1
                    yearly["variables"][name] = {
                        "fallback_max_abs_error": fallback_error,
                        "monthly_source_max_abs_error": source_error,
                        "within_month_max_abs_error": within_error,
                    }
                    if max(fallback_error, source_error, within_error) != 0:
                        result["status"] = "failed"
            result["years"][str(year)] = yearly
    args.output.parent.mkdir(parents=True, exist_ok=True)
    tmp = args.output.with_name(f".{args.output.name}.{uuid4().hex}.tmp")
    tmp.write_text(json.dumps(result, indent=2) + "\n")
    os.replace(tmp, args.output)
    if result["status"] != "passed":
        raise RuntimeError("daily vegetation-history audit failed")


if __name__ == "__main__":
    main()
