#!/usr/bin/env python3
"""Map canonical VIC domain cells missing annual Version-A Cv composition."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cartopy.crs as ccrs
import matplotlib.pyplot as plt
import netCDF4
import numpy as np


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--domain", type=Path, required=True)
    parser.add_argument("--cv-pattern", required=True)
    parser.add_argument("--candidate-pattern", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--figure", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args()
    for path in (args.output, args.figure, args.manifest):
        if path.exists():
            raise FileExistsError(f"refusing to overwrite {path}")
    years = list(range(2003, 2023))
    with netCDF4.Dataset(args.domain) as domain:
        mask = np.ma.filled(domain["mask"][:], 0) > 0
        frac = np.ma.filled(domain["frac"][:], np.nan)
        lat = np.asarray(domain["lat"][:])
        lon = np.asarray(domain["lon"][:])
    missing_count = np.zeros(mask.shape, dtype="u1")
    excluded_sum = np.zeros(mask.shape, dtype="f8")
    annual_counts = []
    for year in years:
        with netCDF4.Dataset(Path(args.cv_pattern.format(year=year))) as cv:
            nveg = np.ma.filled(cv["Nveg"][:], -1)
        missing = mask & (nveg < 0)
        missing_count += missing
        annual_counts.append(int(missing.sum()))
        with netCDF4.Dataset(Path(args.candidate_pattern.format(year=year))) as candidate:
            source_path = Path(candidate.getncattr("modis_source"))
        with netCDF4.Dataset(source_path) as modis:
            raw_water = np.ma.filled(modis["class_fraction"][0], np.nan)
            valid_fraction = np.ma.filled(modis["valid_fraction"][:], np.nan)
            excluded = np.divide(
                raw_water, valid_fraction, out=np.full(mask.shape, np.nan),
                where=np.isfinite(valid_fraction) & (valid_fraction > 0),
            )
        excluded_sum += np.nan_to_num(excluded, nan=0.0)
    ever = mask & (missing_count > 0)
    always = mask & (missing_count == len(years))
    excluded_mean = excluded_sum / len(years)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with netCDF4.Dataset(args.output, "w", format="NETCDF4") as target:
        target.createDimension("lat", len(lat)); target.createDimension("lon", len(lon))
        target.createVariable("lat", "f8", ("lat",))[:] = lat
        target.createVariable("lon", "f8", ("lon",))[:] = lon
        target.createVariable("missing_year_count", "u1", ("lat", "lon"), zlib=True, complevel=4)[:] = missing_count
        target.createVariable("domain_fraction", "f4", ("lat", "lon"), fill_value=np.nan, zlib=True, complevel=4)[:] = np.where(mask, frac, np.nan)
        target.createVariable("mean_excluded_water_fraction", "f4", ("lat", "lon"), fill_value=np.nan, zlib=True, complevel=4)[:] = np.where(mask, excluded_mean, np.nan)
        target.status = "diagnostic only; no gap-filling decision"

    args.figure.parent.mkdir(parents=True, exist_ok=True)
    fig = plt.figure(figsize=(15, 7))
    ax = plt.axes(projection=ccrs.Robinson())
    field = np.where(ever, missing_count, np.nan)
    mesh = ax.pcolormesh(lon, lat, field, transform=ccrs.PlateCarree(), cmap="magma", vmin=1, vmax=20)
    ax.coastlines(linewidth=0.4); ax.set_global(); ax.set_title("Version-A Cv missing years inside canonical VIC domain (2003-2022)")
    fig.colorbar(mesh, ax=ax, orientation="horizontal", pad=0.04, label="number of missing years")
    fig.savefig(args.figure, dpi=180, bbox_inches="tight"); plt.close(fig)

    payload = {
        "schema_version": 1, "status": "diagnostic_not_accepted",
        "canonical_active_cells": int(mask.sum()),
        "annual_missing_active_cells": [{"year": y, "count": c} for y, c in zip(years, annual_counts, strict=True)],
        "ever_missing_active_cells": int(ever.sum()), "always_missing_active_cells": int(always.sum()),
        "ever_missing_domain_fraction": {
            "min": float(np.nanmin(frac[ever])), "median": float(np.nanmedian(frac[ever])), "max": float(np.nanmax(frac[ever]))
        },
        "ever_missing_mean_excluded_water_fraction": {
            "min": float(np.nanmin(excluded_mean[ever])), "median": float(np.nanmedian(excluded_mean[ever])), "max": float(np.nanmax(excluded_mean[ever]))
        },
        "output": str(args.output.resolve()), "figure": str(args.figure.resolve()),
    }
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    args.manifest.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
