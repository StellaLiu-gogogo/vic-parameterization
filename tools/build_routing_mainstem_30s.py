#!/usr/bin/env python3
"""Aggregate native HydroSHEDS 30″ mainstem paths to the VIC 5′ grid."""

from __future__ import annotations

import argparse
import json
import os
from collections import Counter
from pathlib import Path

import netCDF4
import numpy as np
import rasterio
from rasterio.windows import Window

from vic_parameter.routing_upscale import (
    grid_cell_id,
    trace_anchors_vectorized,
)


FILL_INT = -1
STATUS_MEANINGS = {
    -1: "inactive",
    0: "native_sink",
    1: "crossed_to_active_coarse_cell",
    2: "native_nodata",
    3: "invalid_native_direction",
    4: "latitude_edge",
    5: "longitude_edge",
    6: "step_limit",
    7: "target_outside_domain",
    8: "no_valid_accumulation_anchor",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--direction", type=Path, required=True)
    parser.add_argument("--accumulation", type=Path, required=True)
    parser.add_argument("--domain", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--coarse-block-rows", type=int, default=40)
    parser.add_argument("--max-steps", type=int, default=400)
    parser.add_argument("--compression-level", type=int, default=4)
    return parser.parse_args()


def _alignment(source: rasterio.DatasetReader, shape: tuple[int, int]) -> tuple[int, int]:
    coarse_rows, coarse_cols = shape
    if source.height % coarse_rows or source.width % coarse_cols:
        raise ValueError("fine raster shape is not an integer multiple of domain")
    return source.height // coarse_rows, source.width // coarse_cols


def main() -> None:
    args = parse_args()
    for path in (args.output, args.report):
        if path.exists():
            raise FileExistsError(f"refusing to overwrite {path}")
    partial = args.output.with_suffix(args.output.suffix + ".partial")
    if partial.exists():
        raise FileExistsError(f"stale partial exists: {partial}")
    if args.coarse_block_rows < 1:
        raise ValueError("--coarse-block-rows must be positive")

    with netCDF4.Dataset(args.domain) as domain:
        lat = np.asarray(domain["lat"][:], dtype=np.float64)
        lon = np.asarray(domain["lon"][:], dtype=np.float64)
        mask_name = "mask" if "mask" in domain.variables else "run_cell"
        active_south_up = np.ma.filled(domain[mask_name][:], 0).astype(bool)
    active = active_south_up[::-1, :]  # HydroSHEDS is north-to-south.
    coarse_shape = active.shape

    with rasterio.open(args.direction) as direction_source, rasterio.open(
        args.accumulation
    ) as accumulation_source:
        if direction_source.shape != accumulation_source.shape:
            raise ValueError("direction and accumulation raster shapes differ")
        factor_y, factor_x = _alignment(direction_source, coarse_shape)
        if _alignment(accumulation_source, coarse_shape) != (factor_y, factor_x):
            raise ValueError("direction and accumulation aggregation factors differ")
        if (factor_y, factor_x) != (10, 10):
            raise ValueError(f"expected exact 30″→5′ factor 10×10, got {(factor_y, factor_x)}")
        if direction_source.bounds != accumulation_source.bounds:
            raise ValueError("direction and accumulation bounds differ")
        expected_bounds = (
            lon[0] - np.median(np.diff(lon)) / 2,
            lat[0] - np.median(np.diff(lat)) / 2,
            lon[-1] + np.median(np.diff(lon)) / 2,
            lat[-1] + np.median(np.diff(lat)) / 2,
        )
        actual_bounds = tuple(direction_source.bounds)
        if not np.allclose(actual_bounds, expected_bounds, atol=1e-8, rtol=0):
            raise ValueError(
                f"fine raster bounds {actual_bounds} do not match domain {expected_bounds}"
            )
        direction = direction_source.read(1)
        direction_nodata = int(direction_source.nodata or 255)
        accumulation_nodata = int(accumulation_source.nodata or np.iinfo(np.uint32).max)

        downstream_raster = np.full(coarse_shape, FILL_INT, dtype=np.int32)
        status_raster = np.full(coarse_shape, FILL_INT, dtype=np.int8)
        anchor_accumulation = np.full(coarse_shape, FILL_INT, dtype=np.int64)
        fine_steps = np.full(coarse_shape, FILL_INT, dtype=np.int16)
        # Strict routing IDs are row-major on ascending (south-to-north) VIC
        # latitude, while these working arrays are north-to-south.
        id_raster = (
            (coarse_shape[0] - 1 - np.arange(coarse_shape[0], dtype=np.int64))[:, None]
            * coarse_shape[1]
            + np.arange(coarse_shape[1], dtype=np.int64)[None, :]
            + 1
        )
        downstream_raster[active] = id_raster[active].astype(np.int32)

        for row0 in range(0, coarse_shape[0], args.coarse_block_rows):
            row1 = min(row0 + args.coarse_block_rows, coarse_shape[0])
            fine_row0 = row0 * factor_y
            fine_height = (row1 - row0) * factor_y
            accumulation = accumulation_source.read(
                1, window=Window(0, fine_row0, direction_source.width, fine_height)
            )
            shaped = accumulation.reshape(
                row1 - row0, factor_y, coarse_shape[1], factor_x
            ).transpose(0, 2, 1, 3)
            flat = shaped.reshape(row1 - row0, coarse_shape[1], factor_y * factor_x)
            valid = flat != accumulation_nodata
            comparable = np.where(valid, flat, 0)
            local_anchor = np.argmax(comparable, axis=2)
            has_anchor = valid.any(axis=2)
            block_active = active[row0:row1]
            no_anchor = block_active & ~has_anchor
            status_raster[row0:row1][no_anchor] = 8

            local_rows, local_cols = np.where(block_active & has_anchor)
            if not local_rows.size:
                continue
            anchor_index = local_anchor[local_rows, local_cols]
            start_rows = (
                fine_row0 + local_rows * factor_y + anchor_index // factor_x
            )
            start_cols = local_cols * factor_x + anchor_index % factor_x
            target_rows, target_cols, steps, statuses = trace_anchors_vectorized(
                direction,
                start_rows,
                start_cols,
                factor_y=factor_y,
                factor_x=factor_x,
                periodic_longitude=True,
                nodata=direction_nodata,
                max_steps=args.max_steps,
            )
            source_rows = row0 + local_rows
            source_cols = local_cols
            crossed = statuses == 1
            target_active = np.zeros(statuses.size, dtype=bool)
            target_active[crossed] = active[target_rows[crossed], target_cols[crossed]]
            outside = crossed & ~target_active
            statuses[outside] = 7
            accepted = crossed & target_active
            downstream_raster[source_rows[accepted], source_cols[accepted]] = id_raster[
                target_rows[accepted], target_cols[accepted]
            ].astype(np.int32)
            status_raster[source_rows, source_cols] = statuses
            fine_steps[source_rows, source_cols] = steps
            anchor_accumulation[source_rows, source_cols] = flat[
                local_rows, local_cols, anchor_index
            ].astype(np.int64)
            print(
                f"coarse raster rows {row0}:{row1}; "
                f"active processed={source_rows.size}",
                flush=True,
            )

    # Convert all spatial arrays back to ascending VIC latitude.
    id_output = np.full(coarse_shape, FILL_INT, dtype=np.int32)
    id_output[active] = id_raster[active].astype(np.int32)
    arrays = {
        "downstream_id": id_output[::-1],
        "downstream": downstream_raster[::-1],
        "link_status": status_raster[::-1],
        "anchor_accumulation_cells": anchor_accumulation[::-1],
        "fine_path_steps": fine_steps[::-1],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    compression = {
        "zlib": True,
        "complevel": args.compression_level,
        "shuffle": True,
        "fletcher32": True,
    }
    try:
        with netCDF4.Dataset(partial, "w", format="NETCDF4") as output:
            output.createDimension("lat", lat.size)
            output.createDimension("lon", lon.size)
            output.createVariable("lat", "f8", ("lat",))[:] = lat
            output.createVariable("lon", "f8", ("lon",))[:] = lon
            for name, values in arrays.items():
                dtype = values.dtype
                output.createVariable(
                    name, dtype, ("lat", "lon"), fill_value=FILL_INT, **compression
                )[:] = values
            output["lat"].units = "degrees_north"
            output["lon"].units = "degrees_east"
            output["link_status"].flag_values = np.arange(9, dtype=np.int8)
            output["link_status"].flag_meanings = " ".join(
                STATUS_MEANINGS[index] for index in range(9)
            )
            output.source_direction = str(args.direction.resolve())
            output.source_accumulation = str(args.accumulation.resolve())
            output.source_domain = str(args.domain.resolve())
            output.aggregation_method = (
                "maximum native accumulation anchor per 5min cell, then native "
                "D8 trace to first different 5min cell"
            )
            output.periodic_longitude = "true"
            output.scope = (
                "topology-only 30arcsec mainstem comparison candidate; "
                "not a complete VIC routing file"
            )
    except Exception:
        partial.unlink(missing_ok=True)
        raise
    os.replace(partial, args.output)

    active_status = arrays["link_status"][active_south_up]
    report = {
        "output": str(args.output.resolve()),
        "direction": str(args.direction.resolve()),
        "accumulation": str(args.accumulation.resolve()),
        "domain": str(args.domain.resolve()),
        "fine_shape": list(direction.shape),
        "coarse_shape": list(coarse_shape),
        "factor": [factor_y, factor_x],
        "active_cells": int(active_south_up.sum()),
        "status_counts": {
            STATUS_MEANINGS[int(code)]: int(count)
            for code, count in sorted(Counter(active_status.tolist()).items())
        },
        "max_steps": args.max_steps,
        "coarse_block_rows": args.coarse_block_rows,
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
