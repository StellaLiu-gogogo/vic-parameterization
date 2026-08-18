#!/usr/bin/env python3
"""Downscale ISIMIP 0.5-degree sectoral water demand onto the 5-arcmin domain.

Each 0.5-degree cell hands its annual total to the 36 nested 5-arcmin cells in
proportion to population.  Unlike the legacy chain, a parent whose population is
zero everywhere falls back to an even split over its active children instead of
having its demand silently zeroed by ``setmisstoc,0``.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import xarray as xr

from vic_parameter.wateruse_downscale import (
    aggregate_children_to_parent,
    distribute_parent_to_children,
)

SECTORS = {
    "domestic": {"withdrawal": "domww", "consumption": "domwc"},
    "industrial": {"withdrawal": "indww", "consumption": "indwc"},
}

#: ISIMIP3a histsoc is annual 1901-2021 on a grid already clipped to the model
#: latitudes; ISIMIP3b SSP runs 2015-2100 on the full globe, so it needs
#: clipping.  Consumption in the SSP set is ``2015soc``: it carries no scenario
#: differentiation, only withdrawal does.
EXPERIMENTS = {
    "histsoc": {"withdrawal": "{var}_histsoc_annual_1901_2021.nc",
                "consumption": "{cvar}_histsoc_annual_1901_2021.nc", "base_year": 1901},
    "ssp126": {"withdrawal": "{var}-modelavg_ssp126_annual_2015_2100.nc",
               "consumption": "{cvar}_2015soc_annual_2015_2100.nc", "base_year": 2015},
    "ssp370": {"withdrawal": "{var}-modelavg_ssp370_annual_2015_2100.nc",
               "consumption": "{cvar}_2015soc_annual_2015_2100.nc", "base_year": 2015},
}


def load_isimip(path: Path, var: str, year: int, base_year: int, parent_lat: np.ndarray) -> np.ndarray:
    """Read one year and return it on the model's 0.5-degree parent grid."""
    ds = xr.open_dataset(path, decode_times=False)
    field = ds[var].isel(time=year - base_year).values.astype(np.float64)
    field = np.where(np.isfinite(field) & (field < 1e19), field, 0.0)
    src_lat = ds["lat"].values.astype(float)
    if src_lat[0] > src_lat[-1]:  # ISIMIP runs north->south, the domain south->north
        field, src_lat = field[::-1, :], src_lat[::-1]
    index = {round(float(v), 4): i for i, v in enumerate(src_lat)}
    try:
        rows = [index[round(float(v), 4)] for v in parent_lat]
    except KeyError as exc:
        raise SystemExit(f"{path.name}: parent latitude {exc} absent from the source grid")
    return field[rows, :]


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--sector", choices=sorted(SECTORS), required=True)
    p.add_argument("--experiment", choices=sorted(EXPERIMENTS), default="histsoc")
    p.add_argument("--proxy-year", type=int, default=None,
                   help="freeze the population proxy on this year (SSP years have no "
                        "matching population map; using the last historical one keeps "
                        "the 2021/2022 seam free of a proxy switch)")
    p.add_argument("--years", type=int, nargs="+", required=True)
    p.add_argument("--isimip-dir", type=Path,
                   default=Path("/lustre/backup/WUR/ESG/marin052/waterUseForcing/historic"))
    p.add_argument("--population-dir", type=Path, default=Path("work/water_use/population"))
    p.add_argument("--domain", type=Path,
                   default=Path("/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_domain_nogl.nc"))
    p.add_argument("--time-origin", type=int, default=1979)
    p.add_argument("--outdir", type=Path, default=Path("work/water_use/sectors"))
    p.add_argument("--qa", type=Path, default=None)
    args = p.parse_args()

    names = SECTORS[args.sector]
    exp = EXPERIMENTS[args.experiment]
    root = args.isimip_dir if args.experiment == "histsoc" else args.isimip_dir.parent
    indir = root / args.sector / "input"
    ww = indir / exp["withdrawal"].format(var=names["withdrawal"])
    wc = indir / exp["consumption"].format(cvar=names["consumption"])
    for path in (ww, wc):
        if not path.exists():
            raise SystemExit(f"missing ISIMIP input: {path}")

    dom = xr.open_dataset(args.domain)
    lat, lon = dom["lat"].values, dom["lon"].values
    area = dom["area"].values
    active = np.isfinite(dom["mask"].values)

    parent_lat = lat.reshape(-1, 6).mean(axis=1)
    outdir = args.outdir / args.experiment / args.sector
    (outdir / "demand").mkdir(parents=True, exist_ok=True)
    (outdir / "cons").mkdir(parents=True, exist_ok=True)

    reports = []
    for year in args.years:
        # The population dataset stops in 2020; later years reuse the last
        # available map, which is recorded in the QA report rather than hidden.
        pop_year = args.proxy_year or year
        pop_path = args.population_dir / f"population_5min_{pop_year}.nc"
        if not pop_path.exists():
            available = sorted(int(f.stem.split("_")[-1])
                               for f in args.population_dir.glob("population_5min_*.nc"))
            if not available:
                raise SystemExit(f"no population proxy found in {args.population_dir}")
            pop_year = min(available, key=lambda y: (abs(y - pop_year), -y))
            pop_path = args.population_dir / f"population_5min_{pop_year}.nc"
        proxy = xr.open_dataset(pop_path)["population"].values.astype(np.float64)

        parent_ww = load_isimip(ww, names["withdrawal"], year, exp["base_year"], parent_lat)
        child_ww, rep = distribute_parent_to_children(parent_ww, proxy, active=active)

        # Conservation must hold for every parent that has at least one active
        # child; this is the check the legacy chain failed.
        back = aggregate_children_to_parent(child_ww)
        has_active_child = aggregate_children_to_parent(active.astype(np.float64)) > 0
        resid = np.abs(back - parent_ww)[has_active_child]
        scale = np.maximum(np.abs(parent_ww)[has_active_child], 1.0)

        # consumption fraction: the ratio is a property of the parent cell, so it
        # is simply replicated onto the children (no downscaling weight applies)
        parent_wc = load_isimip(wc, names["consumption"], year, exp["base_year"], parent_lat)
        with np.errstate(divide="ignore", invalid="ignore"):
            frac_parent = np.where(parent_ww > 0, parent_wc / parent_ww, 0.0)
        frac_parent = np.clip(frac_parent, 0.0, 1.0)
        child_frac = np.repeat(np.repeat(frac_parent, 6, axis=0), 6, axis=1)

        mm_day = np.where(active, child_ww / area * 1e3 / 365.0, np.nan)
        report = {
            "sector": args.sector, "experiment": args.experiment,
            "year": year, "population_proxy_year": pop_year,
            "parent_total_km3_yr": round(rep["parent_total"] / 1e9, 4),
            "child_total_km3_yr": round(rep["child_total"] / 1e9, 4),
            "relative_error": round(rep["relative_error"], 9),
            "parents_using_population": rep["parents_using_proxy"],
            "parents_using_even_fallback": rep["parents_using_even_fallback"],
            "demand_rescued_by_fallback_km3_yr": None,
            "parents_without_active_child": rep["parents_without_active_child"],
            "lost_km3_yr": round(rep["total_lost"] / 1e9, 5),
            "max_parent_residual_relative": round(float((resid / scale).max()), 12),
            "cells_with_demand": int((child_ww > 0).sum()),
            "max_mm_day": round(float(np.nanmax(mm_day)), 5),
            "consumption_fraction_range": [round(float(child_frac.min()), 4),
                                           round(float(child_frac.max()), 4)],
        }
        # how much demand the fallback saved from the legacy zeroing
        empty_parent = (aggregate_children_to_parent(np.where(proxy > 0, 1.0, 0.0)) <= 0) & has_active_child
        report["demand_rescued_by_fallback_km3_yr"] = round(float(parent_ww[empty_parent].sum()) / 1e9, 5)
        reports.append(report)
        print(json.dumps(report), flush=True)

        days = (np.datetime64(f"{year}-01-01") - np.datetime64(f"{args.time_origin}-01-01")).astype("timedelta64[D]").astype(int)
        for name, values, units, longname, folder in [
            ("demand", mm_day, "mm/day", f"{args.sector} water demand", "demand"),
            ("consumption_fraction", np.where(active, child_frac, np.nan), "fraction",
             f"{args.sector} consumption fraction", "cons"),
        ]:
            ds = xr.Dataset({name: (("time", "lat", "lon"), values.astype(np.float32)[None, :, :])},
                            coords={"time": ("time", [float(days)]), "lat": lat, "lon": lon},
                            attrs={"title": f"{longname} at 5 arc-minute for {year}",
                                   "source_isimip": str(ww if name == "demand" else wc),
                                   "spatial_proxy": f"population 5 arcmin (Yan et al. 2022) {year}",
                                   "method": "parent-to-child split, even fallback where population is absent"})
            ds[name].attrs.update(units=units, long_name=longname)
            ds["time"].attrs.update(units=f"days since {args.time_origin}-01-01 00:00:00",
                                    calendar="standard", standard_name="time", axis="T")
            ds["lat"].attrs.update(units="degrees_north", axis="Y")
            ds["lon"].attrs.update(units="degrees_east", axis="X")
            ds.to_netcdf(outdir / folder / f"{args.sector}_{name}_5min_{year}.nc",
                         encoding={name: {"zlib": True, "complevel": 4, "_FillValue": -9999.0},
                                   "time": {"dtype": "float64", "_FillValue": None}})

    qa = args.qa or (Path("qa/water_use") / f"{args.sector}_{args.experiment}_downscaling.json")
    qa.parent.mkdir(parents=True, exist_ok=True)
    qa.write_text(json.dumps(reports, indent=2))
    print(f"-> {qa}", flush=True)


if __name__ == "__main__":
    main()
