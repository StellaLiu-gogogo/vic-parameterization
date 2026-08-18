#!/usr/bin/env python3
"""Compare bounded VIC outputs from Version A Option 1 and Option 2."""

import argparse
import calendar
import json
from pathlib import Path

import netCDF4
import numpy as np


FLUX_SUM = ("OUT_RUNOFF", "OUT_BASEFLOW", "OUT_EVAP")
FLUX_MEAN = ("OUT_SWNET", "OUT_LWNET", "OUT_LATENT", "OUT_SENSIBLE", "OUT_GRND_FLUX")
STATE = ("OUT_SOIL_MOIST", "OUT_SWE", "OUT_SURF_TEMP")


def values(root, name):
    return np.ma.filled(root[name][:], np.nan).astype(np.float64)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--option1", type=Path, required=True)
    parser.add_argument("--option2", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--year", type=int, default=2020)
    args = parser.parse_args()
    if args.report.exists():
        raise FileExistsError(f"refusing to overwrite {args.report}")
    report = {"schema_version": 1, "status": "diagnostic_pass", "year": args.year, "residuals": {}, "differences": {}, "month_boundary": {}}
    starts = np.cumsum([0] + [calendar.monthrange(args.year, month)[1] for month in range(1, 12)])
    boundary = set(int(index) for index in starts[1:])
    with netCDF4.Dataset(args.option1) as o1, netCDF4.Dataset(args.option2) as o2:
        if len(o1.dimensions["time"]) != len(o2.dimensions["time"]) or len(o1.dimensions["time"]) not in (365, 366):
            raise ValueError("O1/O2 time dimensions differ or are incomplete")
        for name in ("OUT_WATER_ERROR", "OUT_ENERGY_ERROR"):
            one, two = values(o1, name), values(o2, name)
            report["residuals"][name] = {
                "option1_maximum_absolute": float(np.nanmax(np.abs(one))),
                "option2_maximum_absolute": float(np.nanmax(np.abs(two))),
                "option1_mean_absolute": float(np.nanmean(np.abs(one))),
                "option2_mean_absolute": float(np.nanmean(np.abs(two))),
            }
        for name in (*FLUX_SUM, *FLUX_MEAN, *STATE):
            delta = values(o2, name) - values(o1, name)
            item = {
                "maximum_absolute": float(np.nanmax(np.abs(delta))),
                "mean_absolute": float(np.nanmean(np.abs(delta))),
            }
            if name in FLUX_SUM:
                item["maximum_absolute_annual_sum"] = float(np.nanmax(np.abs(np.nansum(delta, axis=0))))
            if name == "OUT_SOIL_MOIST":
                item["maximum_absolute_end_of_year"] = float(np.nanmax(np.abs(delta[-1])))
            report["differences"][name] = item
            spatial_max = np.nanmax(np.abs(delta.reshape(delta.shape[0], -1)), axis=1)
            daily_change = np.abs(np.diff(spatial_max))
            boundary_changes = np.array([daily_change[index - 1] for index in boundary])
            nonboundary_changes = np.array([value for index, value in enumerate(daily_change, start=1) if index not in boundary])
            reference = float(np.percentile(nonboundary_changes, 99))
            peak = float(np.max(boundary_changes, initial=0))
            report["month_boundary"][name] = {
                "maximum_boundary_change": peak,
                "nonboundary_change_p99": reference,
                "boundary_to_nonboundary_p99_ratio": None if reference == 0 else peak / reference,
            }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
