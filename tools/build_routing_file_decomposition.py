#!/usr/bin/env python3
"""Build a VIC FILE decomposition without splitting any routing basin."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import netCDF4
import numpy as np


FILL = np.int32(-1)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def terminal_indices(successor: np.ndarray) -> np.ndarray:
    """Return the terminal active-cell index for each acyclic successor path."""
    terminal = np.full(successor.size, -1, dtype=np.int64)
    for start in range(successor.size):
        if terminal[start] >= 0:
            continue
        path: list[int] = []
        current = start
        seen: set[int] = set()
        while terminal[current] < 0 and successor[current] != current:
            if current in seen:
                raise ValueError(f"non-self routing cycle encountered at active index {current}")
            seen.add(current)
            path.append(current)
            current = int(successor[current])
        endpoint = int(terminal[current]) if terminal[current] >= 0 else current
        terminal[current] = endpoint
        for index in path:
            terminal[index] = endpoint
    return terminal


def balanced_groups(sizes: np.ndarray, group_count: int) -> tuple[np.ndarray, np.ndarray]:
    """Assign intact basins to groups using largest-processing-time scheduling."""
    if not 1 <= group_count <= sizes.size:
        raise ValueError("group count must be between 1 and the routing basin count")
    loads = np.zeros(group_count, dtype=np.int64)
    assignment = np.empty(sizes.size, dtype=np.int32)
    for basin in np.argsort(-sizes, kind="stable"):
        group = int(np.argmin(loads))
        assignment[basin] = group
        loads[group] += int(sizes[basin])
    return assignment, loads


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--routing", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--groups", type=int, default=256)
    args = parser.parse_args()
    for target in (args.output, args.report):
        if target.exists():
            raise FileExistsError(f"refusing to overwrite {target}")

    with netCDF4.Dataset(args.routing) as source:
        ids_grid = np.ma.filled(source["downstream_id"][:], -1).astype(np.int64)
        down_grid = np.ma.filled(source["downstream"][:], -1).astype(np.int64)
        active = ids_grid > 0
        ids = ids_grid[active]
        downstream_ids = down_grid[active]
        if np.unique(ids).size != ids.size:
            raise ValueError("active downstream_id values are not unique")
        order = np.argsort(ids)
        position = np.searchsorted(ids[order], downstream_ids)
        if np.any(position >= ids.size):
            raise ValueError("downstream ID outside active routing set")
        successor = order[position]
        if np.any(ids[successor] != downstream_ids):
            raise ValueError("downstream ID outside active routing set")
        terminal = terminal_indices(successor)
        terminal_cells, routing_basin = np.unique(terminal, return_inverse=True)
        routing_basin = routing_basin.astype(np.int32)
        routing_sizes = np.bincount(routing_basin, minlength=terminal_cells.size)
        group_for_basin, group_loads = balanced_groups(routing_sizes, args.groups)
        groups = group_for_basin[routing_basin]
        if np.any(groups != groups[successor]):
            raise ValueError("decomposition splits at least one routing edge")

        basin_grid = np.full(ids_grid.shape, FILL, dtype=np.int32)
        routing_basin_grid = np.full(ids_grid.shape, FILL, dtype=np.int32)
        basin_grid[active] = groups
        routing_basin_grid[active] = routing_basin
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with netCDF4.Dataset(args.output, "w", format="NETCDF4") as output:
            for dim in ("lat", "lon"):
                output.createDimension(dim, len(source.dimensions[dim]))
                src = source[dim]
                dst = output.createVariable(dim, src.dtype, (dim,))
                dst[:] = src[:]
                dst.setncatts({name: src.getncattr(name) for name in src.ncattrs() if name != "_FillValue"})
            kwargs = {"zlib": True, "complevel": 4, "shuffle": True, "fill_value": FILL}
            basin = output.createVariable("basin", "i4", ("lat", "lon"), **kwargs)
            basin[:] = basin_grid
            basin.long_name = "VIC FILE decomposition group ID"
            basin.units = "1"
            basin.description = "Balanced groups of intact routing basins; read by the VIC routing plugin"
            scientific = output.createVariable("routing_basin", "i4", ("lat", "lon"), **kwargs)
            scientific[:] = routing_basin_grid
            scientific.long_name = "Routing basin ID defined by terminal cell"
            scientific.units = "1"
            scientific.description = "Unique basin per self-terminal, propagated to every upstream cell"
            output.Conventions = "CF-1.8"
            output.title = "VIC global 5 arc-minute routing-aware FILE decomposition"
            output.source_routing = str(args.routing.resolve())
            output.method = "terminal routing basins merged intact by largest-processing-time load balancing"
            output.decomposition_groups = args.groups
            output.routing_basins = int(terminal_cells.size)
            output.inactive_fill_value = int(FILL)

    report = {
        "routing": str(args.routing.resolve()),
        "output": str(args.output.resolve()),
        "active_cells": int(active.sum()),
        "routing_basins": int(terminal_cells.size),
        "decomposition_groups": args.groups,
        "outlet_cells": int(np.count_nonzero(successor == np.arange(successor.size))),
        "cross_group_routing_edges": int(np.count_nonzero(groups != groups[successor])),
        "routing_basin_cell_quantiles": dict(zip(
            ("min", "p50", "p90", "p99", "max"),
            np.quantile(routing_sizes, (0, 0.5, 0.9, 0.99, 1)).tolist(), strict=True,
        )),
        "group_cell_quantiles": dict(zip(
            ("min", "p50", "p90", "p99", "max"),
            np.quantile(group_loads, (0, 0.5, 0.9, 0.99, 1)).tolist(), strict=True,
        )),
        "largest_group_fraction": float(group_loads.max() / active.sum()),
        "sha256": sha256(args.output),
        "vic_configuration": {
            "DECOMPOSITION": "FILE",
            "DECOMPOSITION_PARAMETERS": str(args.output.resolve()),
        },
        "gates": {
            "all_active_cells_assigned": bool(np.all(groups >= 0)),
            "routing_basin_count_matches_outlets": bool(terminal_cells.size == np.count_nonzero(successor == np.arange(successor.size))),
            "no_routing_edge_crosses_group": bool(np.all(groups == groups[successor])),
            "all_groups_nonempty": bool(np.all(group_loads > 0)),
        },
    }
    report["all_gates_pass"] = all(report["gates"].values())
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    if not report["all_gates_pass"]:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
