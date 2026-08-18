#!/usr/bin/env python3
"""Audit and plot A0/A1 Candidate-L parent-crop canopy products."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cartopy.crs as ccrs
import matplotlib.pyplot as plt
import netCDF4
import numpy as np

REGIONS = {
    "Indus-Ganges": (65, 92, 20, 34),
    "North-China-Plain": (110, 122, 30, 41),
    "Nile": (25, 36, 15, 32),
    "Mississippi": (-105, -80, 28, 48),
    "Murray-Darling": (138, 153, -38, -24),
    "South-America": (-75, -45, -40, 5),
    "Southeast-Asia": (95, 125, -10, 25),
    "Sub-Saharan-Africa": (-20, 45, -35, 15),
}


def _read(variable, key) -> np.ndarray:
    return np.ma.asarray(variable[key]).astype("float32").filled(np.nan)


def _save(fig, path: Path, inventory: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=180, bbox_inches="tight")
    plt.close(fig)
    inventory.append(str(path.resolve()))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--coverage", type=Path, required=True)
    parser.add_argument("--canopy", type=Path, required=True)
    parser.add_argument("--figure-dir", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    if args.report.exists():
        raise FileExistsError("refusing to overwrite A0/A1 QA report")
    inventory: list[str] = []
    checks = {}
    counts = {name: np.zeros(6, dtype="int64") for name in ("lai", "fcanopy", "albedo")}
    extrema = {}

    with netCDF4.Dataset(args.coverage) as coverage, netCDF4.Dataset(args.canopy) as canopy:
        lat = np.asarray(coverage["lat"][:]); lon = np.asarray(coverage["lon"][:])
        checks["coordinates_match"] = bool(np.array_equal(lat, canopy["lat"][:]) and np.array_equal(lon, canopy["lon"][:]))
        checks["dimensions"] = bool(canopy["lai"].shape == (240, 1680, 4320))
        for year_index in range(20):
            active = _read(coverage["candidate_crop_fraction"], year_index) > 0
            for month in range(12):
                time = year_index * 12 + month
                for name, limits in (("lai", (0, 10)), ("fcanopy", (0, 1)), ("albedo", (0, 1))):
                    field = _read(canopy[name], time)
                    provenance = np.asarray(canopy[f"{name}_provenance"][time], dtype="u1")
                    checks[f"{name}_active_complete"] = checks.get(f"{name}_active_complete", True) and bool(np.all(np.isfinite(field[active])))
                    checks[f"{name}_inactive_fill"] = checks.get(f"{name}_inactive_fill", True) and bool(np.all(~np.isfinite(field[~active])))
                    checks[f"{name}_range"] = checks.get(f"{name}_range", True) and bool(np.all((field[active] >= limits[0]) & (field[active] <= limits[1])))
                    checks[f"{name}_provenance"] = checks.get(f"{name}_provenance", True) and bool(np.all(provenance[active] > 0) and np.all(provenance[~active] == 0))
                    counts[name] += np.bincount(provenance[active], minlength=6)
                    low = float(np.nanmin(field[active])); high = float(np.nanmax(field[active]))
                    previous = extrema.get(name, (low, high)); extrema[name] = (min(previous[0], low), max(previous[1], high))

        years = np.asarray(coverage["year"][:])
        for year in (2003, 2015, 2022):
            index = int(np.where(years == year)[0][0])
            category = np.asarray(coverage["coverage_category"][index], dtype="u1")
            fig = plt.figure(figsize=(14, 5))
            ax = plt.axes(projection=ccrs.Robinson())
            mesh = ax.pcolormesh(lon, lat, np.ma.masked_where(category == 0, category), transform=ccrs.PlateCarree(), shading="auto", cmap="viridis", vmin=1, vmax=3)
            ax.coastlines(linewidth=0.4); ax.set_global(); fig.colorbar(mesh, ax=ax, shrink=0.7, label="1 dynamic; 2 same-cell static; 3 spatial extension")
            ax.set_title(f"Candidate-L crop canopy coverage category, {year}")
            _save(fig, args.figure_dir / f"A0_coverage_global_{year}.png", inventory)

        provenance = np.asarray(canopy["albedo_provenance"][12 * (2015 - 2003) + 6], dtype="u1")
        for region, extent in REGIONS.items():
            fig = plt.figure(figsize=(7, 5))
            ax = plt.axes(projection=ccrs.PlateCarree())
            mesh = ax.pcolormesh(lon, lat, np.ma.masked_where(provenance == 0, provenance), transform=ccrs.PlateCarree(), shading="auto", cmap="plasma", vmin=1, vmax=5)
            ax.set_extent(extent, crs=ccrs.PlateCarree()); ax.coastlines(linewidth=0.5)
            fig.colorbar(mesh, ax=ax, shrink=0.75, label="A1 albedo provenance")
            ax.set_title(f"{region}: parent-crop albedo provenance, 2015-07")
            _save(fig, args.figure_dir / f"A1_albedo_provenance_2015-07_{region}.png", inventory)

    failed = sorted(name for name, passed in checks.items() if not passed)
    payload = {
        "schema_version": 1,
        "status": "pass" if not failed else "fail",
        "checks": checks,
        "failed_checks": failed,
        "provenance_counts": {name: values.tolist() for name, values in counts.items()},
        "extrema": {name: list(values) for name, values in extrema.items()},
        "figures": inventory,
        "scientific_status": "candidate pending review of spatial-extension maps and distance distributions",
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(payload, indent=2) + "\n")
    if failed:
        raise RuntimeError(f"A0/A1 QA failed: {failed}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
