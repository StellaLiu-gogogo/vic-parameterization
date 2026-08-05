#!/usr/bin/env python3
"""Audit a no-external-inflow monthly VIC routing production gate."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import netCDF4
import numpy as np


MM_TO_M = 1.0e-3
SECONDS_PER_DAY = 86400.0


def filled(variable: netCDF4.Variable, index=...):
    values = variable[index]
    if np.ma.isMaskedArray(values):
        return np.asarray(values.filled(np.nan), dtype=np.float64)
    return np.asarray(values, dtype=np.float64)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--result", type=Path, required=True)
    parser.add_argument("--routing", type=Path, required=True)
    parser.add_argument("--output-json", type=Path, required=True)
    parser.add_argument("--expected-days", type=int, default=31)
    parser.add_argument("--routing-error-max-abs-mm", type=float, default=1.0e-4)
    parser.add_argument("--water-error-volume-fraction", type=float, default=1.0e-4)
    args = parser.parse_args()
    if args.output_json.exists():
        raise FileExistsError(f"refusing to overwrite {args.output_json}")

    with netCDF4.Dataset(args.routing) as routing:
        ids = np.ma.filled(routing["downstream_id"][:], -1)
        downstream = np.ma.filled(routing["downstream"][:], -1)
        active = ids > 0
        outlet = active & (ids == downstream)
        area = np.ma.filled(routing["cell_area"][:], np.nan).astype(np.float64)
    required = (
        "OUT_RUNOFF", "OUT_WATER_ERROR", "OUT_DISCHARGE",
        "OUT_ROUTING_ERROR", "OUT_STREAM_MOIST",
    )
    variable_qa = {}
    daily = []
    total_runoff_volume = 0.0
    total_abs_water_error_volume = 0.0
    routing_error_max_abs = 0.0
    routing_error_nonfinite = 0
    negative_discharge = 0
    finite_discharge = 0
    with netCDF4.Dataset(args.result) as result:
        if result.dimensions["time"].size != args.expected_days:
            raise ValueError(f"expected {args.expected_days} days")
        for name in required:
            if name not in result.variables:
                raise KeyError(f"missing monthly gate variable {name}")
        for day in range(args.expected_days):
            arrays = {name: filled(result[name], day) for name in required}
            for name, values in arrays.items():
                finite_active = np.isfinite(values[active])
                nonfinite = int((~finite_active).sum())
                if nonfinite:
                    if name == "OUT_ROUTING_ERROR":
                        routing_error_nonfinite += nonfinite
                    raise ValueError(f"{name} has {nonfinite} non-finite active values on day {day + 1}")
                inactive_finite = int(np.isfinite(values[~active]).sum())
                if inactive_finite:
                    raise ValueError(f"{name} has finite values outside active mask")
            runoff_volume = float(np.sum(arrays["OUT_RUNOFF"][active] * area[active] * MM_TO_M))
            water_error_volume = float(np.sum(arrays["OUT_WATER_ERROR"][active] * area[active] * MM_TO_M))
            abs_water_error_volume = float(np.sum(np.abs(arrays["OUT_WATER_ERROR"][active]) * area[active] * MM_TO_M))
            routing_error_volume = float(np.sum(arrays["OUT_ROUTING_ERROR"][active] * area[active] * MM_TO_M))
            abs_routing_error_volume = float(np.sum(np.abs(arrays["OUT_ROUTING_ERROR"][active]) * area[active] * MM_TO_M))
            outlet_discharge_volume = float(np.sum(arrays["OUT_DISCHARGE"][outlet]) * SECONDS_PER_DAY)
            stream_storage_volume = float(np.sum(arrays["OUT_STREAM_MOIST"][active] * area[active] * MM_TO_M))
            routing_error_max_abs = max(routing_error_max_abs, float(np.max(np.abs(arrays["OUT_ROUTING_ERROR"][active]))))
            finite_discharge += int(np.isfinite(arrays["OUT_DISCHARGE"][active]).sum())
            negative_discharge += int((arrays["OUT_DISCHARGE"][active] < 0).sum())
            total_runoff_volume += runoff_volume
            total_abs_water_error_volume += abs_water_error_volume
            daily.append({
                "day_index": day + 1,
                "runoff_volume_m3": runoff_volume,
                "land_water_error_volume_m3": water_error_volume,
                "absolute_land_water_error_volume_m3": abs_water_error_volume,
                "routing_error_volume_m3": routing_error_volume,
                "absolute_routing_error_volume_m3": abs_routing_error_volume,
                "outlet_discharge_volume_m3": outlet_discharge_volume,
                "stream_storage_volume_m3": stream_storage_volume,
            })
        for name in required:
            values = filled(result[name])
            selected = values[:, active]
            variable_qa[name] = {
                "units": getattr(result[name], "units", ""),
                "finite_active_values": int(np.isfinite(selected).sum()),
                "minimum": float(np.nanmin(selected)),
                "maximum": float(np.nanmax(selected)),
            }
    water_error_fraction = (
        total_abs_water_error_volume / total_runoff_volume
        if total_runoff_volume > 0 else float("inf")
    )
    gates = {
        "expected_time_steps": len(daily) == args.expected_days,
        "routing_error_finite": routing_error_nonfinite == 0,
        "routing_error_max_abs": routing_error_max_abs <= args.routing_error_max_abs_mm,
        "land_water_error_relative_to_runoff": water_error_fraction <= args.water_error_volume_fraction,
    }
    report = {
        "result": str(args.result.resolve()), "routing": str(args.routing.resolve()),
        "active_cells": int(active.sum()), "outlet_cells": int(outlet.sum()),
        "days": args.expected_days, "routing_force": False,
        "variable_qa": variable_qa,
        "routing_error_max_abs_mm": routing_error_max_abs,
        "total_runoff_volume_m3": total_runoff_volume,
        "total_absolute_land_water_error_volume_m3": total_abs_water_error_volume,
        "absolute_land_water_error_to_runoff_fraction": water_error_fraction,
        "negative_discharge_values": negative_discharge,
        "finite_discharge_values": finite_discharge,
        "negative_discharge_fraction": negative_discharge / finite_discharge,
        "daily": daily, "gates": gates, "all_gates_pass": all(gates.values()),
    }
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: report[key] for key in (
        "routing_error_max_abs_mm", "absolute_land_water_error_to_runoff_fraction",
        "negative_discharge_fraction", "gates", "all_gates_pass",
    )}, indent=2))
    if not report["all_gates_pass"]:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
