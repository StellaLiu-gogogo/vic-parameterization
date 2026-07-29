#!/usr/bin/env python3
"""Inspect date-line outlets against a breached DEM with periodic longitude.

This is evidence generation only.  It never changes flow direction or routing
parameters.
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

import netCDF4
import numpy as np
import rasterio


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("routing_file", type=Path)
    parser.add_argument("breached_dem_tif", type=Path)
    parser.add_argument("output_csv", type=Path)
    parser.add_argument("--minimum-drop-m", type=float, default=0.001)
    args = parser.parse_args()

    with netCDF4.Dataset(args.routing_file) as ds:
        ids = np.asarray(ds["downstream_id"][:].filled(-1), dtype=np.int64)
        downstream = np.asarray(ds["downstream"][:].filled(-1), dtype=np.int64)
        lat = np.asarray(ds["lat"][:], dtype=np.float64)
        lon = np.asarray(ds["lon"][:], dtype=np.float64)
    with rasterio.open(args.breached_dem_tif) as src:
        dem = src.read(1).astype(np.float64)
        if dem.shape != ids.shape:
            raise ValueError("Breached DEM and routing grid shapes differ")
        # GeoTIFF is north-to-south; routing latitude is south-to-north.
        if src.transform.e < 0 and lat[0] < lat[-1]:
            dem = dem[::-1, :]

    active = ids > 0
    outlet = active & (ids == downstream)
    rows = []
    for row in range(ids.shape[0]):
        for col, wrap_col in ((0, ids.shape[1] - 1), (ids.shape[1] - 1, 0)):
            if not outlet[row, col] or not active[row, wrap_col]:
                continue
            candidates = []
            for drow in (-1, 0, 1):
                for dcol in (-1, 0, 1):
                    if drow == 0 and dcol == 0:
                        continue
                    target_row = row + drow
                    target_col = (col + dcol) % ids.shape[1]
                    if (
                        0 <= target_row < ids.shape[0]
                        and active[target_row, target_col]
                    ):
                        drop = dem[row, col] - dem[target_row, target_col]
                        candidates.append((drop, drow, dcol, target_row, target_col))
            best = max(candidates, key=lambda item: item[0])
            best_is_wrap = (col + best[2]) != best[4]
            clear = best_is_wrap and best[0] >= args.minimum_drop_m
            rows.append(
                {
                    "lat": lat[row],
                    "lon": lon[col],
                    "elevation_m": dem[row, col],
                    "best_drop_m": best[0],
                    "best_target_lat": lat[best[3]],
                    "best_target_lon": lon[best[4]],
                    "best_is_periodic_wrap": int(best_is_wrap),
                    "clear_downhill_wrap_candidate": int(clear),
                }
            )

    args.output_csv.parent.mkdir(parents=True, exist_ok=True)
    with args.output_csv.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(
        f"date-line outlets with active wrap neighbour={len(rows)}; "
        f"clear downhill wrap candidates="
        f"{sum(row['clear_downhill_wrap_candidate'] for row in rows)}"
    )


if __name__ == "__main__":
    main()
