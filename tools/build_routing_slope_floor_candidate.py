#!/usr/bin/env python3
"""Create a routing candidate with a minimum effective slope.

Topology, river UH, distance and area are copied unchanged.  ``tp`` and the
grid-cell ``uh_runoff`` are recomputed because those are the only routing
fields that depend on terrain slope in the strict generator.
"""

from __future__ import annotations

import argparse
import os
import shutil
from pathlib import Path

import netCDF4
import numpy as np

from vic_parameter.routing_upscale import calculate_time_to_peak


FILL_FLOAT = 1.0e20


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--slope", type=Path, required=True)
    parser.add_argument("--uh-table", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--slope-floor", type=float, default=1.0e-5)
    parser.add_argument("--slope-variable", default="slope")
    return parser.parse_args()


def runoff_uh_values(
    times: np.ndarray,
    tp: np.ndarray,
    uh_x: np.ndarray,
    uh_y: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Return per-cell normalization and flag cells with a non-zero UH."""
    total = np.zeros(tp.size, dtype=np.float64)
    for time in times:
        total += np.interp(time / tp, uh_x, uh_y, left=uh_y[0], right=uh_y[-1])
    return total, total > 0


def main() -> None:
    args = parse_args()
    if args.slope_floor <= 0:
        raise ValueError("--slope-floor must be positive")
    if args.output.exists():
        raise FileExistsError(f"refusing to overwrite {args.output}")
    partial = args.output.with_suffix(args.output.suffix + ".partial")
    if partial.exists():
        raise FileExistsError(f"stale partial exists: {partial}")

    with netCDF4.Dataset(args.input) as source, netCDF4.Dataset(args.slope) as slopes:
        ids = np.ma.filled(source["downstream_id"][:], -1)
        active = ids > 0
        distance = np.asarray(source["cell_dist"][:][active], dtype=np.float64)
        slope = np.asarray(slopes[args.slope_variable][:], dtype=np.float64)
        if slope.shape != active.shape:
            raise ValueError("slope and routing grids differ")
        slope_active = slope[active]
        if not np.all(np.isfinite(slope_active)):
            raise ValueError("active slope contains non-finite values")
        tp = calculate_time_to_peak(distance, slope_active, args.slope_floor)
        times = np.asarray(source["time"][:], dtype=np.float64)
        runoff_dims = source["uh_runoff"].dimensions
        if runoff_dims != ("time", "lat", "lon"):
            raise ValueError(f"unsupported uh_runoff dimensions: {runoff_dims}")

    uh_table = np.loadtxt(args.uh_table, delimiter=";")
    uh_x = uh_table[:, 0]
    uh_y = uh_table[:, 1]
    normalization, valid = runoff_uh_values(times, tp, uh_x, uh_y)
    if not np.all(valid):
        raise ValueError(f"{int(np.count_nonzero(~valid))} cells have zero UH sum")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(args.input, partial)
    try:
        with netCDF4.Dataset(partial, "r+") as output:
            tp_grid = np.full(active.shape, np.float32(FILL_FLOAT), dtype=np.float32)
            tp_grid[active] = tp.astype(np.float32)
            output["tp"][:, :] = tp_grid
            for index, time in enumerate(times):
                values = np.interp(
                    time / tp, uh_x, uh_y, left=uh_y[0], right=uh_y[-1]
                )
                grid = np.full(active.shape, FILL_FLOAT, dtype=np.float64)
                grid[active] = values / normalization
                output["uh_runoff"][index, :, :] = grid
            output.minimum_effective_slope_m_per_m = args.slope_floor
            output.slope_floor_source = str(args.slope.resolve())
            output.slope_floor_affected_cells = int(
                np.count_nonzero(slope_active < args.slope_floor)
            )
            output.slope_floor_recomputed_fields = "tp uh_runoff"
    except Exception:
        partial.unlink(missing_ok=True)
        raise
    os.replace(partial, args.output)
    print(
        f"created {args.output}; floor={args.slope_floor:g}; "
        f"affected={int(np.count_nonzero(slope_active < args.slope_floor))}; "
        f"max_tp={float(tp.max()):.3f}s"
    )


if __name__ == "__main__":
    main()
