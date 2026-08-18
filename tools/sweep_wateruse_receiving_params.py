#!/usr/bin/env python3
"""Sensitivity of the receiving network to the search radius and area ratio.

Enumerates candidates once per search radius with the area criterion relaxed,
then re-applies each ``min_area_ratio`` in memory, so a full sweep costs about
as much as two generation runs.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import xarray as xr

from vic_parameter.wateruse_receiving import (
    ReceivingConfig,
    candidate_links,
    flow_order_and_accumulation,
    routing_graph_from_fields,
    select_top_sources,
)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--routing", type=Path,
                   default=Path("outputs/routing/v1.0.0_20260804/vic_global_5min_routing_v1.0.0_20260804.nc"))
    p.add_argument("--basins", type=Path,
                   default=Path("outputs/decomposition/v1.0.0_20260808/"
                                "vic_global_5min_file_decomposition_routing_v1.0.0_20260804_groups256_v1.0.0_20260808.nc"))
    p.add_argument("--radii", type=int, nargs="+", default=[1, 2, 3])
    p.add_argument("--ratios", type=float, nargs="+", default=[5, 10, 20, 50, 100])
    p.add_argument("--max-sources", type=int, default=5)
    p.add_argument("--max-distance-km", type=float, default=50.0)
    p.add_argument("--out", type=Path, default=Path("qa/water_use/receiving_parameter_sweep.json"))
    args = p.parse_args()

    routing = xr.open_dataset(args.routing, decode_timedelta=False)
    graph = routing_graph_from_fields(
        routing["downstream_id"].values, routing["downstream"].values,
        routing["cell_area"].values, routing["lat"].values, routing["lon"].values,
    )
    ford, acc = flow_order_and_accumulation(graph)
    rb = xr.open_dataset(args.basins)["routing_basin"].values.ravel().astype(np.int64)
    n_active = int(graph.active.sum())
    print(f"active cells {n_active}", flush=True)

    rows = []
    for radius in args.radii:
        cfg = ReceivingConfig(search_radius=radius, max_distance_km=args.max_distance_km,
                              min_area_ratio=1.0, max_sources=args.max_sources)
        dem, sup, dist, sacc = candidate_links(graph, ford, acc, cfg)
        ratio = np.where(acc[dem] > 0, sacc / np.maximum(acc[dem], 1e-9), np.inf)
        print(f"radius {radius}: {dem.size} raw candidates", flush=True)

        for amin in args.ratios:
            keep = ratio >= amin
            d, s = select_top_sources(dem[keep], sup[keep], dist[keep], sacc[keep], args.max_sources)
            per_cell = np.bincount(d, minlength=graph.cell_id.size) if d.size else np.zeros(graph.cell_id.size, int)
            served = np.bincount(s, minlength=graph.cell_id.size) if s.size else np.zeros(graph.cell_id.size, int)
            with_source = int((per_cell[graph.active] > 0).sum())
            cross = int((rb[d] != rb[s]).sum()) if d.size else 0
            rows.append({
                "search_radius": radius,
                "min_area_ratio": amin,
                "links": int(d.size),
                "cells_with_source": with_source,
                "cells_with_source_pct": round(100.0 * with_source / n_active, 2),
                "mean_sources_per_supplied_cell": round(float(d.size / max(with_source, 1)), 3),
                "max_Nreceiving": int(served.max()),
                "median_distance_km": round(float(np.median(dist[keep])) if keep.any() else 0.0, 2),
                "cross_basin_links": cross,
                "cross_basin_pct": round(100.0 * cross / max(int(d.size), 1), 2),
            })
            print(json.dumps(rows[-1]), flush=True)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps({"active_cells": n_active, "sweep": rows}, indent=2))
    print(f"-> {args.out}", flush=True)


if __name__ == "__main__":
    main()
