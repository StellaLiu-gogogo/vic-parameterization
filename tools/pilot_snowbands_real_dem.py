#!/usr/bin/env python3
"""Run a small, read-only snow-band pilot on representative real DEM cells."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cartopy.crs as ccrs
import matplotlib.pyplot as plt
import netCDF4
import numpy as np
import rasterio
from rasterio.windows import Window

from vic_parameter.snowbands import aggregate_cell, validate_active_cell


DEFAULT_SITES = (
    ("himalaya", 28.0, 86.5),
    ("andes", -20.0, -68.0),
    ("dead_sea_basin", 31.5, 35.5),
    ("netherlands_coast", 53.0, 5.0),
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dem", type=Path, required=True)
    parser.add_argument("--domain", type=Path, required=True)
    parser.add_argument("--output-json", type=Path, required=True)
    parser.add_argument("--output-figure", type=Path, required=True)
    parser.add_argument("--band-width-m", type=float, default=1000.0)
    parser.add_argument("--max-bands", type=int, default=8)
    parser.add_argument("--search-radius-cells", type=int, default=6)
    return parser.parse_args()


def nearest_active(
    mask: np.ndarray,
    lat: np.ndarray,
    lon: np.ndarray,
    target_lat: float,
    target_lon: float,
    radius: int,
) -> tuple[int, int]:
    row0 = int(np.argmin(np.abs(lat - target_lat)))
    col0 = int(np.argmin(np.abs(lon - target_lon)))
    candidates: list[tuple[float, int, int]] = []
    for row in range(max(0, row0 - radius), min(lat.size, row0 + radius + 1)):
        for col in range(max(0, col0 - radius), min(lon.size, col0 + radius + 1)):
            if mask[row, col]:
                distance2 = (lat[row] - target_lat) ** 2 + (
                    lon[col] - target_lon
                ) ** 2
                candidates.append((float(distance2), row, col))
    if not candidates:
        raise RuntimeError(
            f"no active cell near ({target_lat}, {target_lon}) within {radius} cells"
        )
    _, row, col = min(candidates)
    return row, col


def main() -> None:
    args = parse_args()
    for output in (args.output_json, args.output_figure):
        if output.exists():
            raise FileExistsError(f"refusing to overwrite {output}")

    with netCDF4.Dataset(args.domain) as domain, rasterio.open(args.dem) as dem:
        lat = np.asarray(domain["lat"][:], dtype=np.float64)
        lon = np.asarray(domain["lon"][:], dtype=np.float64)
        mask_name = "mask" if "mask" in domain.variables else "run_cell"
        mask = np.ma.filled(domain[mask_name][:], 0).astype(bool)
        factor_y = int(round(np.median(np.diff(lat)) / abs(dem.transform.e)))
        factor_x = int(round(np.median(np.diff(lon)) / abs(dem.transform.a)))
        if dem.shape != (lat.size * factor_y, lon.size * factor_x):
            raise ValueError("DEM and domain grids are not exactly aligned")

        records = []
        for name, target_lat, target_lon in DEFAULT_SITES:
            row, col = nearest_active(
                mask,
                lat,
                lon,
                target_lat,
                target_lon,
                args.search_radius_cells,
            )
            source_row = (lat.size - 1 - row) * factor_y
            source_col = col * factor_x
            fine = dem.read(
                1,
                window=Window(source_col, source_row, factor_x, factor_y),
                masked=True,
            )
            values = np.ma.asarray(fine).compressed().astype(np.float64)
            result = aggregate_cell(
                values,
                band_width_m=args.band_width_m,
                max_bands=args.max_bands,
            )
            validate_active_cell(result)
            records.append(
                {
                    "site": name,
                    "requested_lat": target_lat,
                    "requested_lon": target_lon,
                    "grid_lat": float(lat[row]),
                    "grid_lon": float(lon[col]),
                    "domain_active": True,
                    "valid_dem_pixels": int(values.size),
                    "complete_dem_pixels": int(factor_x * factor_y),
                    "valid_fraction": float(values.size / (factor_x * factor_y)),
                    "minimum_elevation_m": float(values.min()),
                    "maximum_elevation_m": float(values.max()),
                    "mean_elevation_m": result.mean_elevation,
                    "active_bands": result.active_bands,
                    "band_elevation_m": result.elevation.tolist(),
                    "area_fraction": result.area_fraction.tolist(),
                    "weighted_elevation_residual_m": float(
                        np.sum(result.elevation * result.area_fraction)
                        - result.mean_elevation
                    ),
                }
            )

    report = {
        "status": "pass",
        "purpose": "representative real-DEM pilot; not a production parameter file",
        "dem": str(args.dem.resolve()),
        "domain": str(args.domain.resolve()),
        "band_width_m": args.band_width_m,
        "configured_max_bands": args.max_bands,
        "sites": records,
    }
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    projection = ccrs.Robinson()
    fig = plt.figure(figsize=(12, 6))
    ax = plt.axes(projection=projection)
    ax.set_global()
    ax.coastlines(linewidth=0.5)
    ax.gridlines(linewidth=0.25, alpha=0.5)
    scatter = ax.scatter(
        [record["grid_lon"] for record in records],
        [record["grid_lat"] for record in records],
        c=[record["active_bands"] for record in records],
        s=75,
        vmin=1,
        vmax=args.max_bands,
        cmap="viridis",
        edgecolor="black",
        transform=ccrs.PlateCarree(),
        zorder=3,
    )
    for record in records:
        ax.text(
            record["grid_lon"] + 2,
            record["grid_lat"] + 1,
            f"{record['site']}\nN={record['active_bands']}, "
            f"valid={record['valid_dem_pixels']}",
            fontsize=7,
            transform=ccrs.PlateCarree(),
        )
    fig.colorbar(scatter, ax=ax, label="Active snow bands", shrink=0.75)
    ax.set_title("HydroSHEDS 30″ representative snow-band pilot")
    args.output_figure.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.output_figure, dpi=180, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    main()
