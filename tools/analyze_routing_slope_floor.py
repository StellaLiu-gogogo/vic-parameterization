#!/usr/bin/env python3
"""Sensitivity of routing time-to-peak to a minimum effective slope."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

import netCDF4
import numpy as np


def calculate_tp(distance, slope, floor, min_tp=1000.0):
    slope_safe = np.maximum(slope, floor)
    tc = 0.01947 * distance**0.77 / slope_safe**0.385
    tc = np.maximum(tc, min_tp / 60.0)
    duration = np.minimum(0.133 * tc, 0.17 * tc)
    return np.maximum((duration / 2.0 + 0.6 * tc) * 60.0, min_tp)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("routing_file", type=Path)
    parser.add_argument("slope_file", type=Path)
    parser.add_argument("output_csv", type=Path)
    parser.add_argument(
        "--floors", default="1e-8,1e-7,1e-6,1e-5,1e-4",
        help="Comma-separated dimensionless m/m slope floors.",
    )
    args = parser.parse_args()
    with netCDF4.Dataset(args.routing_file) as ds:
        ids = np.asarray(ds["downstream_id"][:].filled(-1))
        distance = np.asarray(ds["cell_dist"][:].filled(np.nan), dtype=np.float64)
    with netCDF4.Dataset(args.slope_file) as ds:
        slope = np.asarray(ds["slope"][:].filled(np.nan), dtype=np.float64)
    active = ids > 0
    distance = distance[active]
    slope = slope[active]
    rows = []
    for floor in (float(value) for value in args.floors.split(",")):
        tp = calculate_tp(distance, slope, floor)
        rows.append(
            {
                "slope_floor_m_per_m": floor,
                "cells_affected": int(np.count_nonzero(slope < floor)),
                "tp_median_s": float(np.percentile(tp, 50)),
                "tp_p95_s": float(np.percentile(tp, 95)),
                "tp_p99_s": float(np.percentile(tp, 99)),
                "tp_max_s": float(tp.max()),
                "tp_gt_2days": int(np.count_nonzero(tp > 2 * 86400)),
                "tp_gt_1year": int(np.count_nonzero(tp > 365.25 * 86400)),
            }
        )
    args.output_csv.parent.mkdir(parents=True, exist_ok=True)
    with args.output_csv.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    for row in rows:
        print(row)


if __name__ == "__main__":
    main()
