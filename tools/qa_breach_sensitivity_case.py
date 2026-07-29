#!/usr/bin/env python3
"""Numerical QA for one buffered Whitebox breach-sensitivity pilot."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import rasterio
from rasterio.windows import from_bounds


VALID_WHITEBOX_D8 = np.array([0, 1, 2, 4, 8, 16, 32, 64, 128])


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-dem", type=Path, required=True)
    parser.add_argument("--breached-dem", type=Path, required=True)
    parser.add_argument("--flowdir", type=Path, required=True)
    parser.add_argument("--core-west", type=float, required=True)
    parser.add_argument("--core-east", type=float, required=True)
    parser.add_argument("--core-south", type=float, required=True)
    parser.add_argument("--core-north", type=float, required=True)
    parser.add_argument("--case-id", required=True)
    parser.add_argument("--region", required=True)
    parser.add_argument("--output", type=Path, required=True)
    return parser.parse_args()


def read_core(path: Path, bounds: tuple[float, float, float, float]):
    with rasterio.open(path) as src:
        window = from_bounds(*bounds, transform=src.transform)
        window = window.round_offsets().round_lengths()
        return src.read(1, window=window, masked=True), src.transform, src.crs


def main() -> None:
    args = parse_args()
    if args.output.exists():
        raise FileExistsError(f"refusing to overwrite {args.output}")
    bounds = (
        args.core_west,
        args.core_south,
        args.core_east,
        args.core_north,
    )
    original, transform_a, crs_a = read_core(args.input_dem, bounds)
    breached, transform_b, crs_b = read_core(args.breached_dem, bounds)
    flowdir, transform_c, crs_c = read_core(args.flowdir, bounds)
    if (
        original.shape != breached.shape
        or original.shape != flowdir.shape
        or transform_a != transform_b
        or transform_a != transform_c
        or crs_a != crs_b
        or crs_a != crs_c
    ):
        raise ValueError("pilot rasters are not aligned")

    valid = ~np.ma.getmaskarray(original)
    valid &= ~np.ma.getmaskarray(breached)
    valid &= ~np.ma.getmaskarray(flowdir)
    original_values = np.asarray(original)[valid].astype(np.float64)
    breached_values = np.asarray(breached)[valid].astype(np.float64)
    direction_values = np.asarray(flowdir)[valid].astype(np.int64)
    if original_values.size == 0:
        raise RuntimeError("core window contains no jointly valid cells")
    delta = breached_values - original_values
    invalid_direction = ~np.isin(direction_values, VALID_WHITEBOX_D8)
    if invalid_direction.any():
        raise RuntimeError(
            f"{int(invalid_direction.sum())} cells contain invalid D8 codes"
        )
    unique, counts = np.unique(direction_values, return_counts=True)
    report = {
        "status": "pass",
        "case_id": args.case_id,
        "region": args.region,
        "core_bounds": list(bounds),
        "valid_core_cells": int(original_values.size),
        "dem_changed_cells": int(np.count_nonzero(np.abs(delta) > 1.0e-7)),
        "dem_changed_fraction": float(
            np.count_nonzero(np.abs(delta) > 1.0e-7) / original_values.size
        ),
        "dem_delta_m": {
            "minimum": float(delta.min()),
            "p01": float(np.percentile(delta, 1)),
            "median": float(np.percentile(delta, 50)),
            "p99": float(np.percentile(delta, 99)),
            "maximum": float(delta.max()),
            "mean_absolute": float(np.mean(np.abs(delta))),
        },
        "lowered_cells": int(np.count_nonzero(delta < -1.0e-7)),
        "raised_cells": int(np.count_nonzero(delta > 1.0e-7)),
        "flow_direction_counts": {
            str(int(code)): int(count) for code, count in zip(unique, counts)
        },
        "zero_direction_cells": int(np.count_nonzero(direction_values == 0)),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
