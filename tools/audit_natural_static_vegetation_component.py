#!/usr/bin/env python3
"""Independent QA and maps for the bundle-ready NAT-S vegetation component."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cartopy.crs as ccrs
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import netCDF4
import numpy as np


def plot(data, lon, lat, path, title, label, cmap, vmin=None, vmax=None):
    fig = plt.figure(figsize=(14, 6.6)); ax = plt.axes(projection=ccrs.Robinson()); ax.set_global()
    mesh = ax.pcolormesh(lon[::2], lat[::2], data[::2, ::2], transform=ccrs.PlateCarree(), shading="auto", cmap=cmap, vmin=vmin, vmax=vmax)
    ax.coastlines(linewidth=0.45); ax.set_title(title)
    bar = fig.colorbar(mesh, ax=ax, orientation="horizontal", pad=0.055, shrink=0.82); bar.set_label(label)
    path.parent.mkdir(parents=True, exist_ok=True); fig.savefig(path, dpi=180, bbox_inches="tight"); plt.close(fig)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--component", required=True); parser.add_argument("--soil", required=True)
    parser.add_argument("--cv-fallback-source", required=True)
    parser.add_argument("--output-dir", required=True); parser.add_argument("--manifest", required=True)
    args = parser.parse_args(); out = Path(args.output_dir); manifest = Path(args.manifest)
    with netCDF4.Dataset(args.component) as component, netCDF4.Dataset(args.soil) as soil, netCDF4.Dataset(args.cv_fallback_source) as cv_source:
        lat, lon = np.asarray(component["lat"][:]), np.asarray(component["lon"][:])
        exact_coordinates = bool(np.array_equal(lat, soil["lat"][:]) and np.array_equal(lon, soil["lon"][:]))
        active = np.ma.filled(soil["run_cell"][:], 0).astype(bool)
        cv = np.ma.filled(component["Cv"][:], np.nan)
        nveg = np.ma.filled(component["Nveg"][:], -9999)
        closure = np.nansum(cv, axis=0)
        expected_nveg = np.count_nonzero(np.nan_to_num(cv[:13]) > 0, axis=0)
        fallback = np.ma.filled(cv_source["cv_barren_fallback_flag"][:], 0).astype(bool)
        pure_barren = active & np.isclose(cv[13], 1) & np.all(np.nan_to_num(cv[:13]) == 0, axis=0)
        positive = cv > 0
        missing = {}; ranges = {}
        limits = {"LAI": (0, 15), "fcanopy": (0, 1), "albedo": (0, 1)}
        for name, (lower, upper) in limits.items():
            values = np.ma.filled(component[name][:], np.nan)
            used = positive[:, None, :, :]
            missing[name] = int(np.count_nonzero(used & ~np.isfinite(values)))
            selected = values[used & np.isfinite(values)]
            ranges[name] = {"min": float(selected.min()), "max": float(selected.max()), "out_of_range": int(np.count_nonzero((selected < lower) | (selected > upper)))}
        fallback_values_ok = True
        for month in range(12):
            fallback_values_ok &= bool(np.all(component["LAI"][13, month][fallback] == 0))
            fallback_values_ok &= bool(np.all(component["fcanopy"][13, month][fallback] == 0))
            fallback_values_ok &= bool(np.allclose(component["albedo"][13, month][fallback], 0.2))
        checks = {
            "exact_soil_coordinates": exact_coordinates, "active_cells": int(active.sum()),
            "cv_closure_bad_cells": int(np.count_nonzero(active & ~np.isclose(closure, 1, atol=1e-5))),
            "nveg_mismatch_cells": int(np.count_nonzero(active & (nveg != expected_nveg))),
            "injected_fallback_cells": int(fallback.sum()),
            "all_pure_barren_cells_including_observed_barren": int(pure_barren.sum()),
            "fallback_values_exact": fallback_values_ok,
            "missing_on_positive_cv_tiles": missing, "physical_ranges": ranges,
            "all_data_variables_zlib": all(component[name].filters().get("zlib", False) for name in ("Cv", "Nveg", "LAI", "fcanopy", "albedo")),
        }
        dominant = np.argmax(np.nan_to_num(cv, nan=-1), axis=0).astype(float) + 1; dominant[~active] = np.nan
        nveg_map = nveg.astype(float); nveg_map[~active] = np.nan
        fallback_map = np.where(active, fallback.astype(float), np.nan)
        figures = []
        for data, filename, title, label, cmap, vmin, vmax in (
            (dominant, "global_nat-s_static_dominant-vic14-class.png", "NAT-S static vegetation component | dominant VIC14 class | global", "VIC class", "tab20", 1, 14),
            (nveg_map, "global_nat-s_static_nveg-excluding-bare.png", "NAT-S static vegetation component | Nveg excluding class 14 bare | global", "Nveg", "viridis", 0, 13),
            (fallback_map, "global_nat-s_static_injected-barren-fallback-only_active-cells.png", "NAT-S static vegetation component | injected barren fallback only (observed barren excluded) | global", "flag", "Reds", 0, 1),
        ):
            path = out / filename; plot(data, lon, lat, path, title, label, cmap, vmin, vmax); figures.append(str(path.resolve()))
    passed = checks["exact_soil_coordinates"] and checks["cv_closure_bad_cells"] == 0 and checks["nveg_mismatch_cells"] == 0 and checks["fallback_values_exact"] and not any(missing.values()) and all(v["out_of_range"] == 0 for v in ranges.values()) and checks["all_data_variables_zlib"]
    report = {"schema_version": 1, "status": "passed" if passed else "failed", "component": str(Path(args.component).resolve()), "soil": str(Path(args.soil).resolve()), "checks": checks, "figures": figures}
    manifest.parent.mkdir(parents=True, exist_ok=True); manifest.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    if not passed: raise SystemExit("static vegetation component QA failed")


if __name__ == "__main__": main()
