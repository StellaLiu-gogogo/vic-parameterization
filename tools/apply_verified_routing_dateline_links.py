#!/usr/bin/env python3
"""Create a routing candidate with verified periodic date-line links.

The source is never modified.  The output must not already exist, and only the
``downstream`` variable is changed.  The six accepted links come from the
machine-readable evidence CSV produced by ``audit_routing_dateline.py``.
"""

from __future__ import annotations

import argparse
import csv
import os
import shutil
from pathlib import Path

import netCDF4
import numpy as np

from vic_parameter.routing_upscale import (
    grid_cell_id,
    verified_dateline_links,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--evidence-csv", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--expected-links", type=int, default=6)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.output.exists():
        raise FileExistsError(f"refusing to overwrite {args.output}")
    partial = args.output.with_suffix(args.output.suffix + ".partial")
    if partial.exists():
        raise FileExistsError(f"stale partial exists: {partial}")

    with args.evidence_csv.open(newline="", encoding="utf-8") as stream:
        records = list(csv.DictReader(stream))
    with netCDF4.Dataset(args.input) as source:
        latitude = np.asarray(source["lat"][:], dtype=np.float64)
        longitude = np.asarray(source["lon"][:], dtype=np.float64)
        links = verified_dateline_links(latitude, longitude, records)
        if len(links) != args.expected_links:
            raise ValueError(
                f"expected {args.expected_links} verified links, found {len(links)}"
            )
        ids = np.ma.filled(source["downstream_id"][:], -1)
        downstream = np.ma.filled(source["downstream"][:], -1)
        for source_row, source_col, target_row, target_col in links:
            source_id = grid_cell_id(source_row, source_col, longitude.size)
            target_id = grid_cell_id(target_row, target_col, longitude.size)
            if ids[source_row, source_col] != source_id:
                raise ValueError("source ID does not follow strict row-major convention")
            if downstream[source_row, source_col] != source_id:
                raise ValueError("verified source is no longer an outlet")
            if ids[target_row, target_col] != target_id:
                raise ValueError("verified target is not active")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(args.input, partial)
    try:
        with netCDF4.Dataset(partial, "r+") as output:
            for source_row, source_col, target_row, target_col in links:
                output["downstream"][source_row, source_col] = grid_cell_id(
                    target_row, target_col, longitude.size
                )
            output.dateline_periodic_repairs = len(links)
            output.dateline_repair_evidence = str(args.evidence_csv.resolve())
            output.dateline_repair_method = (
                "periodic breached-DEM steepest-descent inference; "
                "HydroSHEDS native raster itself is non-periodic"
            )
    except Exception:
        partial.unlink(missing_ok=True)
        raise
    os.replace(partial, args.output)
    print(f"created {args.output} with {len(links)} verified date-line links")


if __name__ == "__main__":
    main()
