#!/usr/bin/env python3
"""Read-only topology audit for a VIC-WUR routing parameter file."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

import netCDF4
import numpy as np


def graph_cycle_lengths(ids: np.ndarray, downstream: np.ndarray) -> list[int]:
    """Return directed-cycle lengths for a graph whose node ids are unique."""
    ids = np.asarray(ids, dtype=np.int64)
    downstream = np.asarray(downstream, dtype=np.int64)
    order = np.argsort(ids)
    sorted_ids = ids[order]
    positions = np.searchsorted(sorted_ids, downstream)
    if np.any(positions == sorted_ids.size) or np.any(sorted_ids[positions] != downstream):
        raise ValueError("At least one downstream id is not an active routing id")
    nxt = order[positions]
    indegree = np.bincount(nxt, minlength=ids.size)
    queue = np.flatnonzero(indegree == 0).tolist()
    head = 0
    while head < len(queue):
        node = queue[head]
        head += 1
        target = nxt[node]
        indegree[target] -= 1
        if indegree[target] == 0:
            queue.append(int(target))
    remaining = np.flatnonzero(indegree > 0)
    seen: set[int] = set()
    lengths: list[int] = []
    for start in remaining:
        if int(start) in seen:
            continue
        node = int(start)
        length = 0
        while node not in seen:
            seen.add(node)
            length += 1
            node = int(nxt[node])
        lengths.append(length)
    return lengths


def coastal_mask(active: np.ndarray) -> np.ndarray:
    """Eight-neighbour coast mask, with periodic longitude."""
    coast = np.zeros_like(active, dtype=bool)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if dy == 0 and dx == 0:
                continue
            shifted = np.roll(active, shift=(dy, dx), axis=(0, 1))
            if dy == 1:
                shifted[0, :] = False
            elif dy == -1:
                shifted[-1, :] = False
            coast |= ~shifted
    return active & coast


def read_filled(variable, fill):
    data = variable[:]
    return np.asarray(data.filled(fill) if np.ma.isMaskedArray(data) else data)


def audit(routing_file: Path) -> dict:
    with netCDF4.Dataset(routing_file) as ds:
        ids = read_filled(ds["downstream_id"], -1).astype(np.int64)
        downstream = read_filled(ds["downstream"], -1).astype(np.int64)
        lat = np.asarray(ds["lat"][:], dtype=np.float64)
        lon = np.asarray(ds["lon"][:], dtype=np.float64)
        active = ids > 0
        id_values = ids[active]
        downstream_values = downstream[active]
        outlet = active & (ids == downstream)
        coast = coastal_mask(active)
        west_edge_outlets = outlet[:, 0]
        east_edge_outlets = outlet[:, -1]
        west_suspect = west_edge_outlets & active[:, -1]
        east_suspect = east_edge_outlets & active[:, 0]
        cycle_lengths = graph_cycle_lengths(id_values, downstream_values)

        summary = {
            "routing_file": str(routing_file.resolve()),
            "shape": list(ids.shape),
            "lat_min": float(lat.min()),
            "lat_max": float(lat.max()),
            "lon_min": float(lon.min()),
            "lon_max": float(lon.max()),
            "active_cells": int(active.sum()),
            "unique_active_ids": int(np.unique(id_values).size),
            "downstream_ids_outside_active_set": int(
                np.count_nonzero(~np.isin(downstream_values, id_values))
            ),
            "outlet_self_loops": int(outlet.sum()),
            "coastal_active_cells": int(coast.sum()),
            "coastal_outlets": int(np.count_nonzero(outlet & coast)),
            "noncoastal_outlets": int(np.count_nonzero(outlet & ~coast)),
            "date_line_edge_outlets": int(
                np.count_nonzero(west_edge_outlets)
                + np.count_nonzero(east_edge_outlets)
            ),
            "date_line_outlets_with_active_wrap_neighbour": int(
                np.count_nonzero(west_suspect) + np.count_nonzero(east_suspect)
            ),
            "cycles_total": len(cycle_lengths),
            "self_cycles": int(sum(length == 1 for length in cycle_lengths)),
            "multi_cell_cycles": int(sum(length > 1 for length in cycle_lengths)),
            "maximum_cycle_length": int(max(cycle_lengths, default=0)),
            "cycle_length_counts": {
                str(key): int(value)
                for key, value in sorted(Counter(cycle_lengths).items())
            },
        }
        for variable in ("cell_dist", "cell_area", "tp"):
            if variable not in ds.variables:
                summary[variable] = {"status": "not_present_topology_only"}
                continue
            values = read_filled(ds[variable], np.nan).astype(np.float64)[active]
            values = values[np.isfinite(values) & (values < 1.0e19)]
            summary[variable] = {
                "minimum": float(values.min()),
                "mean": float(values.mean()),
                "median": float(np.percentile(values, 50)),
                "p95": float(np.percentile(values, 95)),
                "p99": float(np.percentile(values, 99)),
                "maximum": float(values.max()),
                "nonpositive": int(np.count_nonzero(values <= 0)),
            }
            if variable == "tp":
                summary[variable]["greater_than_2_days"] = int(
                    np.count_nonzero(values > 2 * 86400)
                )
                summary[variable]["greater_than_1_year"] = int(
                    np.count_nonzero(values > 365.25 * 86400)
                )
        return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("routing_file", type=Path)
    parser.add_argument("output_json", type=Path)
    args = parser.parse_args()
    report = audit(args.routing_file)
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
