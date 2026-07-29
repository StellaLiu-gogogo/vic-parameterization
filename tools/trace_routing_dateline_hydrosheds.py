#!/usr/bin/env python3
"""Trace suspicious 5′ date-line outlets on native HydroSHEDS 30″ paths."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

import cartopy.crs as ccrs
import matplotlib.pyplot as plt
import numpy as np
import rasterio
from rasterio.windows import Window

from vic_parameter.routing_upscale import ESRI_D8_OFFSETS, select_mainstem_anchor


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidates", type=Path, required=True)
    parser.add_argument("--direction", type=Path, required=True)
    parser.add_argument("--accumulation", type=Path, required=True)
    parser.add_argument("--output-csv", type=Path, required=True)
    parser.add_argument("--output-figure", type=Path, required=True)
    parser.add_argument("--coarse-factor", type=int, default=10)
    parser.add_argument("--max-steps", type=int, default=1000)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    for output in (args.output_csv, args.output_figure):
        if output.exists():
            raise FileExistsError(f"refusing to overwrite {output}")
    with args.candidates.open(encoding="utf-8", newline="") as stream:
        candidates = list(csv.DictReader(stream))

    rows: list[dict[str, object]] = []
    with rasterio.open(args.direction) as direction, rasterio.open(
        args.accumulation
    ) as accumulation:
        if (
            direction.shape != accumulation.shape
            or direction.transform != accumulation.transform
        ):
            raise ValueError("direction and accumulation grids differ")
        factor = args.coarse_factor
        if direction.width % factor or direction.height % factor:
            raise ValueError("fine grid is not divisible by coarse factor")
        coarse_rows = direction.height // factor
        coarse_cols = direction.width // factor

        for candidate in candidates:
            lat = float(candidate["lat"])
            lon = float(candidate["lon"])
            pixel_row, pixel_col = direction.index(lon, lat)
            coarse_row = pixel_row // factor
            coarse_col = pixel_col // factor
            acc_block = accumulation.read(
                1,
                window=Window(
                    coarse_col * factor,
                    coarse_row * factor,
                    factor,
                    factor,
                ),
            )
            local_row, local_col = select_mainstem_anchor(
                acc_block,
                nodata=accumulation.nodata,
            )
            anchor_row = coarse_row * factor + local_row
            anchor_col = coarse_col * factor + local_col
            row, col = anchor_row, anchor_col
            path_crosses_dateline = False
            status = "step_limit"
            steps = 0
            visited: set[tuple[int, int]] = set()
            target_coarse_row, target_coarse_col = coarse_row, coarse_col
            for steps in range(args.max_steps + 1):
                if (row, col) in visited:
                    status = "fine_loop"
                    break
                visited.add((row, col))
                code = int(
                    direction.read(1, window=Window(col, row, 1, 1))[0, 0]
                )
                if code == 0:
                    status = "native_sink"
                    break
                if code == direction.nodata:
                    status = "nodata"
                    break
                if code not in ESRI_D8_OFFSETS:
                    status = "invalid_direction"
                    break
                drow, dcol = ESRI_D8_OFFSETS[code]
                next_row = row + drow
                raw_next_col = col + dcol
                if not 0 <= next_row < direction.height:
                    status = "latitude_edge"
                    break
                next_col = raw_next_col % direction.width
                path_crosses_dateline |= raw_next_col != next_col
                row, col = next_row, next_col
                target_coarse_row = row // factor
                target_coarse_col = col // factor
                if (target_coarse_row, target_coarse_col) != (
                    coarse_row,
                    coarse_col,
                ):
                    status = "crossed_coarse_boundary"
                    steps += 1
                    break

            anchor_x, anchor_y = direction.xy(anchor_row, anchor_col)
            exit_x, exit_y = direction.xy(row, col)
            rows.append(
                {
                    **candidate,
                    "coarse_raster_row": coarse_row,
                    "coarse_col": coarse_col,
                    "anchor_lat": float(anchor_y),
                    "anchor_lon": float(anchor_x),
                    "anchor_accumulation_cells": int(acc_block[local_row, local_col]),
                    "native_status": status,
                    "native_fine_steps": steps,
                    "native_exit_lat": float(exit_y),
                    "native_exit_lon": float(exit_x),
                    "native_target_coarse_row": target_coarse_row,
                    "native_target_coarse_col": target_coarse_col,
                    "native_crosses_dateline": int(path_crosses_dateline),
                    "native_target_is_other_coarse_cell": int(
                        (target_coarse_row, target_coarse_col)
                        != (coarse_row, coarse_col)
                    ),
                    "coarse_grid_shape": f"{coarse_rows}x{coarse_cols}",
                }
            )

    args.output_csv.parent.mkdir(parents=True, exist_ok=True)
    with args.output_csv.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    fig = plt.figure(figsize=(11, 6))
    ax = plt.axes(projection=ccrs.NorthPolarStereo())
    ax.set_extent([-180, 180, 60, 75], crs=ccrs.PlateCarree())
    ax.coastlines(linewidth=0.5)
    ax.gridlines(linewidth=0.25)
    for record in rows:
        crosses = bool(record["native_crosses_dateline"])
        color = "tab:red" if crosses else "tab:blue"
        ax.scatter(
            float(record["lon"]),
            float(record["lat"]),
            color=color,
            s=35,
            transform=ccrs.PlateCarree(),
        )
    ax.set_title(
        "Native HydroSHEDS paths at suspicious date-line outlets\n"
        "red=crosses date line, blue=does not cross"
    )
    args.output_figure.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.output_figure, dpi=180, bbox_inches="tight")
    plt.close(fig)

    print(
        f"candidates={len(rows)}, native date-line crossings="
        f"{sum(int(row['native_crosses_dateline']) for row in rows)}"
    )


if __name__ == "__main__":
    main()
