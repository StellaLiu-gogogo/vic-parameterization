#!/usr/bin/env python3
"""Create a topology candidate that routes one connected lake to one outlet."""

from __future__ import annotations

import argparse
from collections import deque
import json
import os
from pathlib import Path
import shutil

import netCDF4
import numpy as np

from vic_parameter.basin_topology import directed_cycles


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--lake-id", type=int, required=True)
    parser.add_argument("--lake-outlet-id", type=int, required=True)
    parser.add_argument("--outlet-target-id", type=int, required=True)
    parser.add_argument(
        "--terminate-outlet-target",
        action="store_true",
        help="Make the reviewed coastal target a self terminal instead of retaining its old downstream link.",
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists() or args.report.exists():
        raise FileExistsError("refusing to overwrite lake-outlet candidate or report")
    partial = args.output.with_suffix(args.output.suffix + ".partial")
    if partial.exists():
        raise FileExistsError(f"stale partial exists: {partial}")

    with netCDF4.Dataset(args.input) as source:
        ids = np.ma.filled(source["downstream_id"][:], -1).astype(np.int32)
        downstream = np.ma.filled(source["downstream"][:], -1).astype(np.int32)
        lake_ids = np.ma.filled(source["source_lake_id"][:], 0).astype(np.uint32)
        lat = np.asarray(source["lat"][:], dtype=float)
        lon = np.asarray(source["lon"][:], dtype=float)
    original = downstream.copy()
    active = ids > 0
    lake = active & (lake_ids == args.lake_id)
    outlet_positions = np.argwhere(ids == args.lake_outlet_id)
    target_positions = np.argwhere(ids == args.outlet_target_id)
    if len(outlet_positions) != 1 or len(target_positions) != 1:
        raise ValueError("outlet and target IDs must each identify one active cell")
    outlet = tuple(int(value) for value in outlet_positions[0])
    if not lake[outlet]:
        raise ValueError("selected lake outlet is not in the requested lake")

    visited = np.zeros(ids.shape, dtype=bool)
    visited[outlet] = True
    queue = deque([outlet])
    parent: dict[tuple[int, int], tuple[int, int]] = {}
    nrows, ncols = ids.shape
    while queue:
        row, col = queue.popleft()
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                if dr == 0 and dc == 0:
                    continue
                neighbor_row = row + dr
                if not 0 <= neighbor_row < nrows:
                    continue
                neighbor_col = (col + dc) % ncols
                neighbor = (neighbor_row, neighbor_col)
                if lake[neighbor] and not visited[neighbor]:
                    visited[neighbor] = True
                    parent[neighbor] = (row, col)
                    queue.append(neighbor)
    if np.count_nonzero(visited & lake) != np.count_nonzero(lake):
        raise ValueError("lake mask has multiple components; explicit component policy required")
    for source_position, target_position in parent.items():
        downstream[source_position] = int(ids[target_position])
    downstream[outlet] = args.outlet_target_id
    target = tuple(int(value) for value in target_positions[0])
    if args.terminate_outlet_target:
        downstream[target] = args.outlet_target_id

    active_ids = ids[active]
    cycles = directed_cycles(active_ids, downstream[active])
    if cycles:
        raise ValueError(f"lake consolidation creates {len(cycles)} non-self cycles")
    lake_terminals_before = int(np.count_nonzero(lake & (original == ids)))
    lake_terminals_after = int(np.count_nonzero(lake & (downstream == ids)))
    lake_external_edges = int(np.count_nonzero(lake & ~np.isin(downstream, ids[lake])))
    if lake_terminals_after != 0 or lake_external_edges != 1:
        raise RuntimeError("lake candidate does not have exactly one external edge and zero internal terminals")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(args.input, partial)
    try:
        with netCDF4.Dataset(partial, "r+") as output:
            output["downstream"][:] = downstream
            output.consolidated_lake_id = args.lake_id
            output.consolidated_lake_outlet_id = args.lake_outlet_id
            output.consolidated_lake_outlet_target_id = args.outlet_target_id
            output.consolidated_lake_target_is_terminal = int(args.terminate_outlet_target)
            output.consolidated_lake_method = "eight-neighbour breadth-first tree to reviewed unique external outlet"
            output.consolidated_lake_scope = "versioned diagnostic candidate; not a frozen final product"
    except Exception:
        partial.unlink(missing_ok=True)
        raise
    os.replace(partial, args.output)
    changed = lake & (original != downstream)
    report = {
        "input": str(args.input), "output": str(args.output),
        "lake_id": args.lake_id, "lake_cells": int(lake.sum()),
        "lake_outlet_id": args.lake_outlet_id,
        "lake_outlet_lat": float(lat[outlet[0]]), "lake_outlet_lon": float(lon[outlet[1]]),
        "outlet_target_id": args.outlet_target_id,
        "outlet_target_lat": float(lat[target[0]]), "outlet_target_lon": float(lon[target[1]]),
        "outlet_target_terminated": args.terminate_outlet_target,
        "changed_lake_links": int(changed.sum()),
        "lake_terminals_before": lake_terminals_before,
        "lake_terminals_after": lake_terminals_after,
        "lake_external_edges_after": lake_external_edges,
        "self_links_before": int(np.count_nonzero(active & (original == ids))),
        "self_links_after": int(np.count_nonzero(active & (downstream == ids))),
        "nonself_cycles_after": 0,
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
