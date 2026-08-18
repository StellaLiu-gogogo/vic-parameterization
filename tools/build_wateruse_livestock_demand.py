#!/usr/bin/env python3
"""Downscale national livestock water demand onto the 5-arcmin domain.

National totals come from FAOSTAT head counts times the Chapagain & Hoekstra
(2003) per-head coefficients; they are spread within each country in proportion
to the GLW4 density of that same species, weighted by fractional country
coverage so border cells are shared rather than assigned whole.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
import xarray as xr
import yaml

from vic_parameter.wateruse_country_grid import (
    CountryFractions,
    distribute_national_totals,
    expand_alias_groups,
)
from vic_parameter.wateruse_livestock import (
    AGGREGATE_AREA_CODES,
    REGION_CODE_FLOOR,
    national_demand,
    subgroup_share,
)

GLW_FILES = {
    "Bf": "5_Bf_2015_Da.tif", "Ct": "5_Ct_2015_Da.tif", "Ch": "5_Ch_2015_Da.tif",
    "Dk": "5_Dk_2015_Da.tif", "Gt": "5_Gt_2015_Da.tif", "Ho": "5_Ho_2015_Da.tif",
    "Pg": "5_Pg_2015_Da.tif", "Sh": "5_Sh_2015_Da.tif",
}


def load_glw(path: Path, lat: np.ndarray) -> np.ndarray:
    """Read a global 5-arcmin GLW raster and clip it onto the model latitudes."""
    with rasterio.open(path) as src:
        data = src.read(1).astype(np.float64)
        nodata = src.nodata
        top, res = src.bounds.top, src.res[1]
    data = np.where(np.isfinite(data) & (data != nodata), data, 0.0)
    data = np.maximum(data, 0.0)

    src_lat = top - (np.arange(data.shape[0]) + 0.5) * res
    index = {round(float(v), 6): i for i, v in enumerate(src_lat)}
    rows = [index[round(float(v), 6)] for v in lat]
    return data[rows, :]


def faostat_to_m49(area_codes_csv: Path) -> dict[int, int]:
    tbl = pd.read_csv(area_codes_csv, encoding="latin-1")
    out = {}
    for _, row in tbl.iterrows():
        code = int(row["Area Code"])
        m49 = str(row["M49 Code"]).strip().lstrip("'")
        if m49.isdigit():
            out[code] = int(m49)
    return out


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--faostat-dir", type=Path, default=Path("data/raw/water_use/faostat"))
    p.add_argument("--glw-dir", type=Path,
                   default=Path("/lustre/backup/WUR/ESG/marin052/waterUseForcing/livestock/input"))
    p.add_argument("--coefficients", type=Path,
                   default=Path("configs/water_use/livestock_water_coefficients_ch2003.yaml"))
    p.add_argument("--country-fractions", type=Path,
                   default=Path("work/water_use/country/country_fractions_5min_nogl.nc"))
    p.add_argument("--domain", type=Path,
                   default=Path("/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_domain_nogl.nc"))
    p.add_argument("--years", type=int, nargs="+", default=[2015])
    p.add_argument("--hold-stocks-from", type=int, default=2021,
                   help="years after this reuse that year's head counts (v1 decision)")
    p.add_argument("--outdir", type=Path, default=Path("work/water_use/livestock"))
    p.add_argument("--time-origin", type=int, default=1979,
                   help="reference year for the CF time axis")
    p.add_argument("--qa", type=Path, default=Path("qa/water_use/livestock_downscaling.json"))
    args = p.parse_args()

    dom = xr.open_dataset(args.domain)
    lat, lon = dom["lat"].values, dom["lon"].values
    active = np.isfinite(dom["mask"].values)
    area = dom["area"].values

    cf_ds = xr.open_dataset(args.country_fractions)
    fractions = CountryFractions(
        country=cf_ds["country"].values.astype(np.int64),
        cell=cf_ds["cell"].values.astype(np.int64),
        fraction=cf_ds["fraction"].values.astype(np.float64),
        shape=(lat.size, lon.size),
    )

    stocks = pd.read_parquet(args.faostat_dir / "faostat_livestock_stocks_head.parquet")
    raw = pd.read_csv(args.faostat_dir / "Production_Crops_Livestock_E_All_Data_(Normalized).csv",
                      encoding="latin-1",
                      usecols=["Area Code", "Item", "Element Code", "Year", "Value"])

    def subgroup(element: int, item: str, mult: float) -> pd.DataFrame:
        sel = raw[(raw["Element Code"] == element) & (raw["Item"] == item)
                  & (~raw["Area Code"].isin(AGGREGATE_AREA_CODES))
                  & (raw["Area Code"] < REGION_CODE_FLOOR)]
        return (sel.rename(columns={"Area Code": "area_code", "Year": "year"})
                   .assign(head=lambda d: d["Value"] * mult)[["area_code", "year", "head"]])

    coefficients = yaml.safe_load(args.coefficients.read_text())
    splits = {
        "Ct": (subgroup_share(stocks, subgroup(5318, "Raw milk of cattle", 1.0), "Ct"), "dairy_cattle"),
        "Ch": (subgroup_share(stocks, subgroup(5313, "Hen eggs in shell, fresh", 1000.0), "Ch"), "laying_hen"),
    }
    demand = national_demand(stocks, coefficients, splits)

    m49 = faostat_to_m49(args.faostat_dir / "Production_Crops_Livestock_E_AreaCodes.csv")
    fractions = expand_alias_groups(fractions)
    grid_countries = set(np.unique(fractions.country).tolist())
    proxies = {sp: load_glw(args.glw_dir / f, lat) for sp, f in GLW_FILES.items()}
    print("GLW proxies loaded: " + ", ".join(f"{k}={v.sum():.3g}" for k, v in proxies.items()), flush=True)

    args.outdir.mkdir(parents=True, exist_ok=True)
    reports = []
    for year in args.years:
        source_year = min(year, args.hold_stocks_from)
        total = np.zeros((lat.size, lon.size))
        year_requested = 0.0
        unmapped = 0.0
        for species, proxy in proxies.items():
            sel = demand[(demand["year"] == source_year) & (demand["species"] == species)]
            national = {}
            for code, value in zip(sel["area_code"], sel["demand_m3_yr"]):
                un = m49.get(int(code))
                if un is None or un not in grid_countries:
                    unmapped += float(value)
                    continue
                national[un] = national.get(un, 0.0) + float(value)
            year_requested += sum(national.values())
            total += distribute_national_totals(national, fractions, proxy, active=active)

        mm_day = np.where(active, total / area * 1e3 / 365.0, np.nan)
        report = {
            "year": year, "stocks_from_year": source_year,
            "national_total_km3_yr": round(year_requested / 1e9, 4),
            "gridded_total_km3_yr": round(float(total.sum()) / 1e9, 4),
            "relative_error": round((float(total.sum()) - year_requested) / year_requested, 8),
            "unmapped_national_total_km3_yr": round(unmapped / 1e9, 6),
            "cells_with_demand": int((total > 0).sum()),
            "max_mm_day": round(float(np.nanmax(mm_day)), 5),
            "mean_mm_day_over_land": round(float(np.nanmean(mm_day)), 7),
        }
        reports.append(report)
        print(json.dumps(report), flush=True)

        out = args.outdir / f"livestock_demand_5min_{year}.nc"
        # VIC reads FORCE_YEAR files at record 0 and validates the start-year file
        # against the meteorological clock, so every file carries exactly one
        # timestep dated 1 January with a CF-legal unit and an explicit calendar
        # (see docs/WaterUse_forcing时间接口源码契约.md).
        days = (np.datetime64(f"{year}-01-01") - np.datetime64(f"{args.time_origin}-01-01")).astype("timedelta64[D]").astype(int)
        ds = xr.Dataset(
            {"demand": (("time", "lat", "lon"), mm_day.astype(np.float32)[None, :, :])},
            coords={"time": ("time", [float(days)]), "lat": lat, "lon": lon},
            attrs={
                "title": f"Livestock water demand at 5 arc-minute for {year}",
                "units_note": "demand in mm/day; drinking + service water",
                "coefficients": "Chapagain & Hoekstra (2003) Tables 3.8 and 3.9, mixed farming system",
                "head_counts": f"FAOSTAT stocks {source_year}",
                "spatial_proxy": "GLW4 2015 per-species density with fractional country coverage",
            },
        )
        ds["demand"].attrs.update(units="mm/day", long_name="livestock water demand")
        ds["time"].attrs.update(
            units=f"days since {args.time_origin}-01-01 00:00:00",
            calendar="standard", standard_name="time", axis="T",
        )
        ds["lat"].attrs.update(units="degrees_north", axis="Y", standard_name="latitude")
        ds["lon"].attrs.update(units="degrees_east", axis="X", standard_name="longitude")
        ds.to_netcdf(out, encoding={
            "demand": {"zlib": True, "complevel": 4, "_FillValue": -9999.0},
            "time": {"dtype": "float64", "_FillValue": None},
        })

    args.qa.parent.mkdir(parents=True, exist_ok=True)
    args.qa.write_text(json.dumps(reports, indent=2))
    print(f"-> {args.qa}", flush=True)


if __name__ == "__main__":
    main()
