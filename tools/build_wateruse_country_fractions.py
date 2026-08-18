#!/usr/bin/env python3
"""Burn country polygons onto the 5-arcmin domain with fractional coverage."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import geopandas as gpd
import numpy as np
import xarray as xr
from rasterio.features import rasterize
from rasterio.transform import from_origin

from vic_parameter.wateruse_country_grid import fractions_from_subgrid


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--borders", type=Path,
                   default=Path("/lustre/backup/WUR/ESG/marin052/waterUseForcing/input/ThematicMapping/TM_WORLD_BORDERS.shp"))
    p.add_argument("--domain", type=Path,
                   default=Path("/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_domain_nogl.nc"))
    p.add_argument("--code-field", default="UN", help="polygon attribute holding the UN M49 code")
    p.add_argument("--subsample", type=int, default=10, help="sub-cells per 5-arcmin cell edge")
    p.add_argument("--band-rows", type=int, default=240, help="5-arcmin rows per processing band")
    p.add_argument("--out", type=Path, default=Path("work/water_use/country/country_fractions_5min_nogl.nc"))
    args = p.parse_args()

    dom = xr.open_dataset(args.domain)
    lat, lon = dom["lat"].values, dom["lon"].values
    ny, nx = lat.size, lon.size
    res = 360.0 / nx
    ascending = lat[0] < lat[-1]
    top = lat.max() + res / 2.0

    borders = gpd.read_file(args.borders)
    shapes = [(geom, int(code)) for geom, code in zip(borders.geometry, borders[args.code_field])
              if geom is not None and code and int(code) > 0]
    print(f"{len(shapes)} country polygons; grid {ny}x{nx}; subsample {args.subsample}", flush=True)

    sub = args.subsample
    sub_res = res / sub
    parts = []
    for start in range(0, ny, args.band_rows):
        stop = min(start + args.band_rows, ny)
        # rows are burned north-down regardless of the domain's storage order
        band_top = top - start * res
        transform = from_origin(-180.0, band_top, sub_res, sub_res)
        burned = rasterize(
            shapes, out_shape=((stop - start) * sub, nx * sub),
            transform=transform, fill=0, dtype="int32",
        )
        cf = fractions_from_subgrid(burned, sub)
        cf.cell += start * nx  # shift into the global north-down index space
        parts.append(cf)
        print(f"  rows {start}-{stop}: {cf.country.size} (country, cell) pairs", flush=True)

    country = np.concatenate([p.country for p in parts])
    cell = np.concatenate([p.cell for p in parts])
    fraction = np.concatenate([p.fraction for p in parts])

    if ascending:  # flip north-down indices onto the south-up domain
        row, col = np.divmod(cell, nx)
        cell = (ny - 1 - row) * nx + col

    covered = np.zeros(ny * nx)
    np.add.at(covered, cell, fraction)
    active = np.isfinite(dom["mask"].values).ravel()
    summary = {
        "countries": int(np.unique(country).size),
        "pairs": int(country.size),
        "cells_with_any_country": int((covered > 0).sum()),
        "active_cells": int(active.sum()),
        "active_cells_without_country": int((active & (covered <= 0)).sum()),
        "cells_with_multiple_countries": int(
            (np.bincount(cell, minlength=ny * nx) > 1).sum()
        ),
        "max_fraction_sum": float(covered.max()),
    }
    print(json.dumps(summary, indent=2), flush=True)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    ds = xr.Dataset(
        {
            "country": ("pair", country.astype(np.int32)),
            "cell": ("pair", cell.astype(np.int64)),
            "fraction": ("pair", fraction.astype(np.float32)),
            "coverage": (("lat", "lon"), covered.reshape(ny, nx).astype(np.float32)),
        },
        coords={"lat": lat, "lon": lon},
        attrs={
            "title": "Fractional country coverage on the VIC global 5 arc-minute no-Greenland domain",
            "source_polygons": str(args.borders),
            "code_field": f"{args.code_field} (UN M49, joins FAOSTAT 'M49 Code')",
            "subsample": args.subsample,
            "summary": json.dumps(summary),
            "comment": "Sparse (country, cell, fraction) triples; fractions of a cell sum to <=1.",
        },
    )
    enc = {v: {"zlib": True, "complevel": 4} for v in ds.data_vars}
    ds.to_netcdf(args.out, encoding=enc)
    print(f"wrote {args.out} ({args.out.stat().st_size/1e6:.1f} MB)", flush=True)


if __name__ == "__main__":
    main()
