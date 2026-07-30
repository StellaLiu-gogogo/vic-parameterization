#!/usr/bin/env python3
"""Audit native HydroSHEDS ACC/DIR alignment using downstream monotonicity."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np
import rasterio
from rasterio.windows import Window

from vic_parameter.routing_upscale import ESRI_D8_OFFSETS


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--direction", type=Path, required=True)
    parser.add_argument("--accumulation", type=Path, required=True)
    parser.add_argument("--output-json", type=Path, required=True)
    parser.add_argument("--block-rows", type=int, default=500)
    args = parser.parse_args()
    if args.output_json.exists():
        raise FileExistsError(f"refusing to overwrite {args.output_json}")

    counts = Counter()
    direction_counts = Counter()
    with rasterio.open(args.direction) as direction_source, rasterio.open(
        args.accumulation
    ) as accumulation_source:
        if direction_source.shape != accumulation_source.shape:
            raise ValueError("raster shapes differ")
        if direction_source.transform != accumulation_source.transform:
            raise ValueError("raster transforms differ")
        if direction_source.bounds != accumulation_source.bounds:
            raise ValueError("raster bounds differ")
        height, width = direction_source.shape
        acc_nodata = int(accumulation_source.nodata)
        for row0 in range(0, height, args.block_rows):
            row1 = min(height, row0 + args.block_rows)
            halo0 = max(0, row0 - 1)
            halo1 = min(height, row1 + 1)
            direction = direction_source.read(
                1, window=Window(0, row0, width, row1 - row0)
            )
            accumulation = accumulation_source.read(
                1, window=Window(0, halo0, width, halo1 - halo0)
            )
            unique, frequency = np.unique(direction, return_counts=True)
            direction_counts.update(
                {int(code): int(count) for code, count in zip(unique, frequency)}
            )
            source_acc = accumulation[row0 - halo0:row1 - halo0]
            for code, (drow, dcol) in ESRI_D8_OFFSETS.items():
                source_rows, source_cols = np.where(direction == code)
                if not source_rows.size:
                    continue
                global_target_rows = row0 + source_rows + drow
                target_cols = source_cols + dcol
                inside = (
                    (global_target_rows >= 0)
                    & (global_target_rows < height)
                    & (target_cols >= 0)
                    & (target_cols < width)
                )
                counts["valid_direction_pixels"] += int(source_rows.size)
                counts["target_outside_raster"] += int((~inside).sum())
                source_rows = source_rows[inside]
                source_cols = source_cols[inside]
                target_rows = global_target_rows[inside] - halo0
                target_cols = target_cols[inside]
                current = source_acc[source_rows, source_cols]
                target = accumulation[target_rows, target_cols]
                valid_acc = (current != acc_nodata) & (target != acc_nodata)
                counts["valid_acc_pairs"] += int(valid_acc.sum())
                counts["acc_nodata_pair"] += int((~valid_acc).sum())
                current = current[valid_acc]
                target = target[valid_acc]
                counts["target_acc_greater"] += int((target > current).sum())
                counts["target_acc_equal"] += int((target == current).sum())
                counts["target_acc_smaller"] += int((target < current).sum())

    valid_pairs = counts["valid_acc_pairs"]
    report = {
        "direction": str(args.direction.resolve()),
        "accumulation": str(args.accumulation.resolve()),
        "shape": [height, width],
        "transform_equal": True,
        "bounds_equal": True,
        "direction_code_counts": dict(sorted(direction_counts.items())),
        "flow_accumulation_pair_counts": dict(counts),
        "downstream_acc_non_decreasing_fraction": (
            (counts["target_acc_greater"] + counts["target_acc_equal"]) / valid_pairs
        ),
        "downstream_acc_smaller_fraction": counts["target_acc_smaller"] / valid_pairs,
    }
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
