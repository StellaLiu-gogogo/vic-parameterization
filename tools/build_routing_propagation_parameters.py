#!/usr/bin/env python3
"""Attach strict-compatible propagation fields to a reviewed 5 min topology."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

import netCDF4
import numpy as np

from vic_parameter.routing_parameters import (
    FLOAT_FILL,
    inflow_unit_hydrograph,
    link_distances,
    runoff_unit_hydrograph,
    time_to_peak,
)


def arguments() -> argparse.Namespace:
    p = argparse.ArgumentParser()
    p.add_argument("--topology", type=Path, required=True)
    p.add_argument("--slope", type=Path, required=True)
    p.add_argument("--uh-table", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--slope-variable", default="slope")
    p.add_argument("--slope-floor", type=float, default=1e-5)
    p.add_argument("--legacy-zero-only", action="store_true")
    p.add_argument("--min-tp", type=float, default=1000.0)
    p.add_argument("--velocity", type=float, default=1.0)
    p.add_argument("--diffusion", type=float, default=2000.0)
    p.add_argument("--rout-steps", type=int, default=24)
    p.add_argument("--rout-ndays", type=int, default=2)
    p.add_argument("--compression", type=int, default=7)
    return p.parse_args()


def main() -> None:
    a = arguments()
    if a.output.exists():
        raise FileExistsError(f"refusing to overwrite {a.output}")
    partial = a.output.with_suffix(a.output.suffix + ".partial")
    if partial.exists():
        raise FileExistsError(f"stale partial exists: {partial}")
    for path in (a.topology, a.slope, a.uh_table):
        if not path.is_file():
            raise FileNotFoundError(path)

    with netCDF4.Dataset(a.topology) as topo, netCDF4.Dataset(a.slope) as slopes:
        lat = np.asarray(topo["lat"][:], dtype=np.float64)
        lon = np.asarray(topo["lon"][:], dtype=np.float64)
        ids = np.ma.filled(topo["downstream_id"][:], -1).astype(np.int32)
        downstream = np.ma.filled(topo["downstream"][:], -1).astype(np.int32)
        active = ids > 0
        slope = np.ma.filled(slopes[a.slope_variable][:], np.nan).astype(np.float64)
        if slope.shape != active.shape:
            raise ValueError("slope and topology grids differ")
        distance, area = link_distances(ids, downstream, lat, lon)
        tp = time_to_peak(
            distance[active],
            slope[active],
            slope_floor=a.slope_floor,
            min_tp=a.min_tp,
            zero_only=a.legacy_zero_only,
        )
        active_mask = (
            np.ma.filled(topo["active_mask"][:], -1).astype(np.int32)
            if "active_mask" in topo.variables
            else np.where(active, 1, -1).astype(np.int32)
        )
    table = np.loadtxt(a.uh_table, delimiter=";")
    times = np.arange(
        0, a.rout_steps * a.rout_ndays * 3600 + 1, 3600, dtype=np.float64
    )
    runoff = runoff_unit_hydrograph(times, tp, table[:, 0], table[:, 1])
    inflow = inflow_unit_hydrograph(
        times, distance[active], velocity=a.velocity, diffusion=a.diffusion
    )

    a.output.parent.mkdir(parents=True, exist_ok=True)
    try:
        with netCDF4.Dataset(partial, "w", format="NETCDF4") as out:
            out.createDimension("lat", lat.size)
            out.createDimension("lon", lon.size)
            out.createDimension("time", times.size)
            for name, values, units in (
                ("lat", lat, "degrees_north"),
                ("lon", lon, "degrees_east"),
                ("time", times, "seconds"),
            ):
                var = out.createVariable(name, "f8", (name,), fill_value=np.nan)
                var[:] = values
                var.units = units
            z = {"zlib": True, "complevel": a.compression}
            specs = (
                ("downstream_id", "i4", -1, ids),
                ("downstream", "i4", -1, downstream),
                ("cell_dist", "f8", FLOAT_FILL, distance),
                ("cell_area", "f8", FLOAT_FILL, area),
                ("active_mask", "i4", -1, active_mask),
            )
            for name, dtype, fill, values in specs:
                var = out.createVariable(name, dtype, ("lat", "lon"), fill_value=fill, **z)
                var[:] = values
            tp_grid = np.full(active.shape, np.float32(FLOAT_FILL), np.float32)
            tp_grid[active] = tp.astype(np.float32)
            out.createVariable(
                "tp", "f4", ("lat", "lon"), fill_value=np.float32(FLOAT_FILL), **z
            )[:] = tp_grid
            for name, values in (("uh_runoff", runoff), ("uh_inflow", inflow)):
                var = out.createVariable(
                    name,
                    "f8",
                    ("time", "lat", "lon"),
                    fill_value=FLOAT_FILL,
                    chunksizes=(1, min(240, lat.size), lon.size),
                    **z,
                )
                grid = np.full(active.shape, FLOAT_FILL, dtype=np.float64)
                for i in range(times.size):
                    grid.fill(FLOAT_FILL)
                    grid[active] = values[i]
                    var[i] = grid
            out.title = "VIC routing topology with strict-compatible propagation parameters"
            out.generator = "tools/build_routing_propagation_parameters.py"
            out.topology_file = str(a.topology.resolve())
            out.slope_file = str(a.slope.resolve())
            out.slope_floor_m_per_m = a.slope_floor
            out.slope_floor_policy = (
                "replace slope == 0 only"
                if a.legacy_zero_only
                else "maximum(slope, slope_floor)"
            )
            out.min_tp_seconds = a.min_tp
            out.velocity = a.velocity
            out.diffusion = a.diffusion
            out.inactive_integer_fill = -1
            out.inactive_float_fill = FLOAT_FILL
    except Exception:
        partial.unlink(missing_ok=True)
        raise
    os.replace(partial, a.output)
    print(f"created {a.output}; active={int(active.sum())}; max_tp={tp.max():.6g}")


if __name__ == "__main__":
    main()
