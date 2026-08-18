#!/usr/bin/env python3
"""Audit a continuous multiyear VIC comparison of Version A O1 and O2."""

import argparse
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
    parser.add_argument("--water-tolerance", type=float, default=1e-3)
    parser.add_argument("--energy-tolerance", type=float, default=1e-3)
    args = parser.parse_args()
    if args.report.exists():
        raise FileExistsError(f"refusing to overwrite {args.report}")

    report = {"schema_version": 1, "residuals": {}, "differences": {}, "month_boundary": {}}
    with netCDF4.Dataset(args.option1) as o1, netCDF4.Dataset(args.option2) as o2:
        if len(o1.dimensions["time"]) != len(o2.dimensions["time"]):
            raise ValueError("O1/O2 time dimensions differ")
        time = o1["time"]
        dates = netCDF4.num2date(time[:], time.units, getattr(time, "calendar", "standard"))
        years = np.asarray([date.year for date in dates])
        unique_years = np.unique(years)
        expected = sum(366 if year % 4 == 0 else 365 for year in unique_years)
        if len(dates) != expected or not np.array_equal(unique_years, np.arange(unique_years[0], unique_years[-1] + 1)):
            raise ValueError("time axis is not a complete continuous calendar-year sequence")
        report["period"] = {"start_year": int(unique_years[0]), "end_year": int(unique_years[-1]), "days": len(dates)}
        boundary = np.asarray([index for index, date in enumerate(dates) if index and date.day == 1 and date.month != dates[index - 1].month])

        residual_pass = True
        for name, tolerance in (("OUT_WATER_ERROR", args.water_tolerance), ("OUT_ENERGY_ERROR", args.energy_tolerance)):
            one, two = values(o1, name), values(o2, name)
            item = {
                "tolerance": tolerance,
                "option1_maximum_absolute": float(np.nanmax(np.abs(one))),
                "option2_maximum_absolute": float(np.nanmax(np.abs(two))),
                "option1_mean_absolute": float(np.nanmean(np.abs(one))),
                "option2_mean_absolute": float(np.nanmean(np.abs(two))),
                "yearly_maximum_absolute": {},
                "maximum_absolute_full_period_signed_sum_per_cell": float(
                    max(np.nanmax(np.abs(np.nansum(one, axis=0))), np.nanmax(np.abs(np.nansum(two, axis=0))))
                ),
            }
            item["full_period_signed_sum"] = {
                "option1": float(np.nansum(one)), "option2": float(np.nansum(two))
            }
            item["maximum_absolute_cumulative_path"] = {
                "option1": float(np.nanmax(np.abs(np.nancumsum(one, axis=0)))),
                "option2": float(np.nanmax(np.abs(np.nancumsum(two, axis=0)))),
            }
            for year in unique_years:
                selection = years == year
                item["yearly_maximum_absolute"][str(year)] = {
                    "option1": float(np.nanmax(np.abs(one[selection]))),
                    "option2": float(np.nanmax(np.abs(two[selection]))),
                }
            item["pass"] = item["option1_maximum_absolute"] <= tolerance and item["option2_maximum_absolute"] <= tolerance
            residual_pass &= item["pass"]
            report["residuals"][name] = item

        for name in (*FLUX_SUM, *FLUX_MEAN, *STATE):
            delta = values(o2, name) - values(o1, name)
            item = {"maximum_absolute_daily": float(np.nanmax(np.abs(delta))), "mean_absolute_daily": float(np.nanmean(np.abs(delta)))}
            if name in FLUX_SUM:
                item["maximum_absolute_full_period_sum"] = float(np.nanmax(np.abs(np.nansum(delta, axis=0))))
                item["maximum_absolute_annual_sum"] = {
                    str(year): float(np.nanmax(np.abs(np.nansum(delta[years == year], axis=0))))
                    for year in unique_years
                }
            if name in STATE:
                item["maximum_absolute_end_of_year"] = {
                    str(year): float(np.nanmax(np.abs(delta[np.flatnonzero(years == year)[-1]])))
                    for year in unique_years
                }
            report["differences"][name] = item
            spatial_max = np.nanmax(np.abs(delta.reshape(delta.shape[0], -1)), axis=1)
            daily_change = np.abs(np.diff(spatial_max))
            boundary_changes = daily_change[boundary - 1]
            nonboundary = np.ones(daily_change.shape, dtype=bool)
            nonboundary[boundary - 1] = False
            reference = float(np.percentile(daily_change[nonboundary], 99))
            peak = float(np.max(boundary_changes, initial=0))
            report["month_boundary"][name] = {
                "maximum_boundary_change": peak,
                "nonboundary_change_p99": reference,
                "boundary_to_nonboundary_p99_ratio": None if reference == 0 else peak / reference,
            }

    report["checks"] = {"complete_continuous_period": True, "water_and_energy_residuals": residual_pass}
    report["status"] = "pass" if all(report["checks"].values()) else "fail"
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    if report["status"] != "pass":
        raise RuntimeError("multiyear VIC conservation audit failed")


if __name__ == "__main__":
    main()
