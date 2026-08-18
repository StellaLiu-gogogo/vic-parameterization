#!/usr/bin/env python3
"""Build a 5-arcmin population count field from the Yan et al. (2022) tiles.

The source tiles are per-continent 1 km rasters in six different projected CRS,
holding the population **count** of each source cell.

Five tiles use equal-area Albers projections, where a 1 km cell really is one
square kilometre, so the count is numerically the same as a density and the
legacy chain (bilinear warp, then multiply by the geographic cell area) happens
to conserve the total.  The Asia tile is World_Robinson, which is **not**
equal-area: there the count is not a density, and that chain over-counts by
11.7% (measured for 2000).  Since Asia holds most of the world population the
global proxy comes out about 7% too high.

Each tile is therefore warped with ``-r sum``, which distributes source cell
values into target cells by overlap area and is exactly conservative for both
projection families (measured: 100.00% for Europe and for Asia).  No area
multiplication follows.  The continental tiles do not overlap, so the
accumulation into 5-arcmin cells is a plain sum.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import rasterio

CONTINENTS = ["af", "as", "eu", "na", "oc", "sa"]
EARTH_RADIUS_KM = 6371.0088
SUB = 10  # 30 arcsec sub-cells per 5 arcmin cell edge


def snap(value: float, step: float, up: bool) -> float:
    return (np.ceil(value / step) if up else np.floor(value / step)) * step


def row_area_km2(lat_top: float, dlat: float, n: int, dlon: float) -> np.ndarray:
    edges = np.radians(lat_top - np.arange(n + 1) * dlat)
    return (np.sin(edges[:-1]) - np.sin(edges[1:])) * EARTH_RADIUS_KM**2 * np.radians(dlon)


def warp_tile(src: Path, dst: Path, res: float) -> None:
    with rasterio.open(src) as s:
        bounds = rasterio.warp.transform_bounds(s.crs, "EPSG:4326", *s.bounds)
    step = 1.0 / 12.0  # snap to the 5-arcmin grid so sub-cells nest exactly
    lon_min, lon_max = bounds[0], bounds[2]
    if not (lon_min < lon_max):
        # The Asia tile is Robinson centred on 100E, so its footprint crosses the
        # antimeridian and transform_bounds returns an inverted longitude range.
        # Fall back to the full longitude span rather than guessing the seam.
        lon_min, lon_max = -180.0, 180.0
    te = [snap(lon_min, step, False), snap(bounds[1], step, False),
          snap(lon_max, step, True), snap(bounds[3], step, True)]
    te = [max(te[0], -180.0), max(te[1], -90.0), min(te[2], 180.0), min(te[3], 90.0)]
    subprocess.run(
        ["gdalwarp", "-q", "-overwrite", "-t_srs", "EPSG:4326", "-r", "sum",
         "-srcnodata", "-3.4028235e+38", "-dstnodata", "0",
         "-te", *[f"{v:.10f}" for v in te], "-tr", f"{res:.12f}", f"{res:.12f}",
         "-ot", "Float64", str(src), str(dst)],
        check=True, capture_output=True,
    )


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--year", type=int, required=True)
    p.add_argument("--tiles", type=Path,
                   default=Path("/lustre/backup/WUR/ESG/marin052/waterUseForcing/historic/population/input/_dpyear_1km"))
    p.add_argument("--domain", type=Path,
                   default=Path("/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_domain_nogl.nc"))
    p.add_argument("--outdir", type=Path, default=Path("work/water_use/population"))
    args = p.parse_args()

    import xarray as xr
    dom = xr.open_dataset(args.domain)
    lat, lon = dom["lat"].values, dom["lon"].values
    ny, nx = lat.size, lon.size
    res5 = 360.0 / nx
    res30s = res5 / SUB

    # accumulate on the full 5-arcmin globe, then clip onto the model latitudes
    gny, gnx = int(180 / res5), nx
    glob = np.zeros((gny, gnx), dtype=np.float64)
    top = 90.0

    per_continent = {}
    with tempfile.TemporaryDirectory() as tmp:
        for cont in CONTINENTS:
            matches = sorted((args.tiles / f"{cont}_dp_1km").glob(f"*dp{args.year}.tif"))
            if not matches:
                per_continent[cont] = None
                continue
            dst = Path(tmp) / f"{cont}.tif"
            warp_tile(matches[0], dst, res30s)
            # Read in stripes of SUB rows and aggregate on the fly; the Asia
            # tile spans the whole globe at 30 arcsec and does not fit in memory.
            with rasterio.open(dst) as s:
                t = s.transform
                sny, snx = s.height, s.width
                if sny % SUB or snx % SUB:
                    raise SystemExit(f"{cont}: warped grid {(sny, snx)} not divisible by {SUB}")
                row0 = int(round((top - t.f) / res5))
                col0 = int(round((t.c + 180.0) / res5))
                tile_total = 0.0
                for r in range(0, sny, SUB * 60):
                    rows_here = min(SUB * 60, sny - r)
                    band = s.read(1, window=rasterio.windows.Window(0, r, snx, rows_here))
                    band = np.where(np.isfinite(band) & (band > 0), band, 0.0).astype(np.float64)
                    # -r sum already yields counts; multiplying by cell area here
                    # would double-count (Europe would drop to 55% of the source).
                    agg = band.reshape(rows_here // SUB, SUB, snx // SUB, SUB).sum(axis=(1, 3))
                    gr = row0 + r // SUB
                    glob[gr:gr + agg.shape[0], col0:col0 + agg.shape[1]] += agg
                    tile_total += float(band.sum())
                    del band, agg
            per_continent[cont] = tile_total

    src_lat = top - (np.arange(gny) + 0.5) * res5
    index = {round(float(v), 6): i for i, v in enumerate(src_lat)}
    rows = [index[round(float(v), 6)] for v in lat]
    field = glob[rows, :]

    active = np.isfinite(dom["mask"].values)
    report = {
        "year": args.year,
        "global_population": round(float(glob.sum()), 1),
        "population_on_domain": round(float(field.sum()), 1),
        "population_on_active_cells": round(float(field[active].sum()), 1),
        "per_continent": {k: (round(v, 1) if v is not None else None) for k, v in per_continent.items()},
        "cells_with_population": int((field > 0).sum()),
        "active_cells_without_population": int((active & (field <= 0)).sum()),
    }
    print(json.dumps(report), flush=True)

    args.outdir.mkdir(parents=True, exist_ok=True)
    out = args.outdir / f"population_5min_{args.year}.nc"
    ds = xr.Dataset({"population": (("lat", "lon"), field.astype(np.float32))},
                    coords={"lat": lat, "lon": lon},
                    attrs={"title": f"Population count per 5 arc-minute cell, {args.year}",
                           "source": "Yan et al. (2022) Sci Data 9:640; doi 10.6084/m9.figshare.19387406",
                           "method": "per-continent conservative (-r sum) warp to 30 arcsec, summed to 5 arcmin",
                           "summary": json.dumps(report)})
    ds["population"].attrs.update(units="people", long_name="population count")
    ds.to_netcdf(out, encoding={"population": {"zlib": True, "complevel": 4}})
    (args.outdir / f"population_5min_{args.year}.json").write_text(json.dumps(report, indent=2))
    print(f"wrote {out}", flush=True)


if __name__ == "__main__":
    main()
