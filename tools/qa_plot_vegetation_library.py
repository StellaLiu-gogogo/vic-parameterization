#!/usr/bin/env python3
"""QA and map the VIC14 vegetation-library candidate."""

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


def draw(data, lon, lat, output, title, label, cmap="viridis"):
    fig = plt.figure(figsize=(14, 6.5))
    ax = plt.axes(projection=ccrs.Robinson())
    ax.set_global()
    mesh = ax.pcolormesh(lon, lat, data, shading="auto", transform=ccrs.PlateCarree(), cmap=cmap)
    ax.coastlines(linewidth=0.45)
    ax.set_title(title)
    fig.colorbar(mesh, ax=ax, orientation="horizontal", pad=0.055, shrink=0.82, label=label)
    fig.savefig(output, dpi=180, bbox_inches="tight")
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--library", required=True)
    parser.add_argument("--parameter", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--cv-threshold", type=float, default=0.001)
    args = parser.parse_args()
    output = Path(args.output_dir)
    output.mkdir(parents=True, exist_ok=True)
    report = {"schema_version": 1, "library": str(Path(args.library).resolve()), "checks": {}, "figures": []}

    with netCDF4.Dataset(args.library) as lib, netCDF4.Dataset(args.parameter) as param:
        lon, lat = lib["lon"][:], lib["lat"][:]
        active = np.ma.filled(param["run_cell"][:], 0).astype(bool)
        cv = np.ma.filled(param["Cv"][:], 0.0)
        dominant = np.argmax(np.where(cv > args.cv_threshold, cv, -1), axis=0)
        any_tile = np.max(cv, axis=0) > args.cv_threshold
        yy, xx = np.indices(active.shape)
        finite_failures = 0
        class_stats = {}
        for name in ("overstory", "rarc", "rmin", "RGL", "rad_atten", "wind_atten", "trunk_ratio", "wind_h", "veg_rough", "displacement"):
            values = lib[name]
            class_stats[name] = {}
            for veg in range(14):
                present = active & (cv[veg] > args.cv_threshold)
                subset = np.ma.array(values[veg])[:, present].compressed() if values.ndim == 4 else np.ma.array(values[veg])[present].compressed()
                finite_failures += int(np.count_nonzero(~np.isfinite(subset)))
                class_stats[name][str(veg + 1)] = {
                    "present_tile_count": int(present.sum()),
                    "min": float(subset.min()) if subset.size else None,
                    "max": float(subset.max()) if subset.size else None,
                    "unique_count": int(np.unique(subset).size),
                }
        rough_month_diff = np.ma.max(np.ma.abs(lib["veg_rough"][:] - lib["veg_rough"][:, :1]), axis=(1, 2, 3)).filled(np.nan)
        disp_month_diff = np.ma.max(np.ma.abs(lib["displacement"][:] - lib["displacement"][:, :1]), axis=(1, 2, 3)).filled(np.nan)
        report["checks"] = {
            "finite_failure_count": finite_failures,
            "maximum_monthly_roughness_difference": np.nanmax(rough_month_diff).item(),
            "maximum_monthly_displacement_difference": np.nanmax(disp_month_diff).item(),
            "classes": class_stats,
        }

        maps = {
            "height_m": np.ma.filled(lib["displacement"][:, 0] / 0.67, np.nan),
            "roughness_m": np.ma.filled(lib["veg_rough"][:, 0], np.nan),
            "overstory_flag": np.ma.array(lib["overstory"][:], dtype=float).filled(np.nan),
            "rmin_s_m": np.ma.filled(lib["rmin"][:], np.nan),
            "RGL_W_m2": np.ma.filled(lib["RGL"][:], np.nan),
        }
        for label, by_class in maps.items():
            data = by_class[dominant, yy, xx]
            data[~active | ~any_tile] = np.nan
            path = output / f"global_dominant_vegetation_{label}.png"
            draw(data, lon, lat, path, f"Dominant vegetation {label.replace('_', ' ')}", label, "tab20" if label == "overstory_flag" else "viridis")
            report["figures"].append(str(path.resolve()))

    manifest = Path(args.manifest)
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if report["checks"]["finite_failure_count"]:
        raise SystemExit("vegetation library QA failed")


if __name__ == "__main__":
    main()
