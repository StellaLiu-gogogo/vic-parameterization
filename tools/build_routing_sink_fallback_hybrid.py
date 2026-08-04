#!/usr/bin/env python3
"""Build a mainstem topology with basin-constrained fallback only at sinks."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import netCDF4
import numpy as np

from vic_parameter.basin_topology import directed_cycles


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mainstem", type=Path, required=True)
    parser.add_argument("--basin", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists() or args.report.exists():
        raise FileExistsError("refusing to overwrite hybrid candidate")
    with netCDF4.Dataset(args.mainstem) as main, netCDF4.Dataset(args.basin) as basin:
        lat = np.asarray(main["lat"][:])
        lon = np.asarray(main["lon"][:])
        ids = np.ma.filled(main["downstream_id"][:], -1).astype(np.int32)
        downstream = np.ma.filled(main["downstream"][:], -1).astype(np.int32)
        basin_downstream = np.ma.filled(basin["downstream"][:], -1).astype(np.int32)
        basin_reason = np.ma.filled(basin["topology_reason"][:], -1).astype(np.int8)
        source_basin = np.ma.filled(basin["source_basin_id"][:], 0)
        source_lake = np.ma.filled(basin["source_lake_id"][:], 0)
        anchor_acc = np.ma.filled(basin["anchor_accumulation_cells"][:], 0)
        active = ids > 0
        original_sink = active & (downstream == ids)
        legal_reason = np.isin(basin_reason, [1, 2, 3])
        fallback = original_sink & legal_reason & (basin_downstream != ids)
        downstream[fallback] = basin_downstream[fallback]

    active_ids = ids[active]
    active_downstream = downstream[active]
    fallback_active = fallback[active]
    acc_active = anchor_acc[active]
    cycles = directed_cycles(active_ids, active_downstream)
    reverted = np.zeros(active_ids.size, dtype=bool)
    for cycle in cycles:
        eligible = cycle[fallback_active[cycle]]
        if not eligible.size:
            raise RuntimeError("new cycle lacks a sink-fallback edge")
        chosen = int(eligible[np.argmin(acc_active[eligible])])
        active_downstream[chosen] = active_ids[chosen]
        reverted[chosen] = True
    if directed_cycles(active_ids, active_downstream):
        raise RuntimeError("hybrid still contains a non-self cycle")
    downstream[active] = active_downstream
    status = np.full(ids.shape, -1, dtype=np.int8)
    status[active] = 0
    status[original_sink] = 3
    status[fallback] = 1
    active_status = status[active]
    active_status[reverted] = 2
    status[active] = active_status

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with netCDF4.Dataset(args.output, "w", format="NETCDF4") as out:
        out.createDimension("lat", lat.size)
        out.createDimension("lon", lon.size)
        out.createVariable("lat", "f8", ("lat",))[:] = lat
        out.createVariable("lon", "f8", ("lon",))[:] = lon
        z = {"zlib": True, "complevel": 4, "shuffle": True}
        out.createVariable("downstream_id", "i4", ("lat", "lon"), fill_value=-1, **z)[:] = ids
        out.createVariable("downstream", "i4", ("lat", "lon"), fill_value=-1, **z)[:] = downstream
        flag = out.createVariable("hybrid_status", "i1", ("lat", "lon"), fill_value=-1, **z)
        flag[:] = status
        flag.flag_values = np.arange(4, dtype=np.int8)
        flag.flag_meanings = "mainstem_link sink_fallback fallback_reverted_cycle retained_terminal"
        out.createVariable("source_basin_id", "u8", ("lat", "lon"), fill_value=0, **z)[:] = source_basin
        out.createVariable("source_lake_id", "u4", ("lat", "lon"), fill_value=0, **z)[:] = source_lake
        out.mainstem_topology = str(args.mainstem.resolve())
        out.basin_fallback_topology = str(args.basin.resolve())
        out.scope = "topology-only diagnostic candidate"
    report = {
        "mainstem": str(args.mainstem),
        "basin_fallback": str(args.basin),
        "active_cells": int(active.sum()),
        "original_mainstem_sinks": int(original_sink.sum()),
        "legal_sink_fallbacks_considered": int(fallback.sum()),
        "cycles_after_fallback": len(cycles),
        "fallbacks_reverted_to_break_cycles": int(reverted.sum()),
        "final_self_links": int((active & (downstream == ids)).sum()),
        "final_nonself_cycles": 0,
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
