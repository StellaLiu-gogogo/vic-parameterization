#!/usr/bin/env python3
"""Numerically audit Root-A and create global/region Cartopy acceptance maps."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import cartopy.crs as ccrs
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import netCDF4
import numpy as np


REGIONS = {
    "amazon": (-82, -44, -22, 10),
    "nile": (24, 40, -5, 32),
    "indus_ganges": (65, 94, 5, 37),
    "yangtze": (90, 123, 23, 36),
    "mackenzie": (-140, -102, 52, 70),
}


def sha256(path: Path, block_size: int = 16 * 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(block_size):
            digest.update(block)
    return digest.hexdigest()


def plot_map(data, lon, lat, path: Path, title: str, label: str, *, extent=None, cmap="viridis"):
    fig = plt.figure(figsize=(14, 6.5))
    ax = plt.axes(projection=ccrs.Robinson() if extent is None else ccrs.PlateCarree())
    if extent is None:
        ax.set_global()
    else:
        ax.set_extent(extent, crs=ccrs.PlateCarree())
    mesh = ax.pcolormesh(lon, lat, data, transform=ccrs.PlateCarree(), shading="auto", cmap=cmap)
    ax.coastlines(linewidth=0.45)
    ax.set_title(title)
    cbar = fig.colorbar(mesh, ax=ax, orientation="horizontal", pad=0.055, shrink=0.82)
    cbar.set_label(label)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=180, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True)
    parser.add_argument("--parameter", required=True, help="Parameter file supplying run_cell, Cv, and soil depth")
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--cv-threshold", type=float, default=0.001)
    args = parser.parse_args()

    root_path = Path(args.root)
    parameter_path = Path(args.parameter)
    output_dir = Path(args.output_dir)
    manifest_path = Path(args.manifest)
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)

    report = {
        "schema_version": 1,
        "product": str(root_path.resolve()),
        "parameter_reference": str(parameter_path.resolve()),
        "cv_threshold": args.cv_threshold,
        "checks": {},
        "figures": [],
    }
    with netCDF4.Dataset(root_path) as root, netCDF4.Dataset(parameter_path) as parameter:
        lon = np.asarray(root["lon"][:])
        lat = np.asarray(root["lat"][:])
        active = np.ma.filled(parameter["run_cell"][:], 0).astype(bool)
        cv = np.ma.filled(parameter["Cv"][:], 0.0)
        soil_depth = np.ma.filled(parameter["depth"][:], np.nan).sum(axis=0)
        root_depth = root["root_depth"][:]
        root_fract = root["root_fract"][:]

        class_checks = {}
        bad_fraction_tiles = 0
        negative_values = 0
        for veg in range(root_depth.shape[0]):
            present = active & (cv[veg] > args.cv_threshold)
            depths = np.ma.array(root_depth[veg, :, :, :])[:, present]
            fractions = np.ma.array(root_fract[veg, :, :, :])[:, present]
            dvals = depths.compressed()
            fvals = fractions.compressed()
            sums = np.ma.sum(fractions, axis=0).filled(np.nan)
            vegetated = veg not in (10, 13)
            expected_sum = 1.0 if vegetated else 0.0
            bad = int(np.count_nonzero(~np.isclose(sums, expected_sum, atol=1e-6)))
            bad_fraction_tiles += bad
            negative_values += int(np.count_nonzero(dvals < 0) + np.count_nonzero(fvals < 0))
            class_checks[str(veg + 1)] = {
                "present_tile_count": int(present.sum()),
                "root_depth_min": float(dvals.min()) if dvals.size else None,
                "root_depth_max": float(dvals.max()) if dvals.size else None,
                "root_fraction_min": float(fvals.min()) if fvals.size else None,
                "root_fraction_max": float(fvals.max()) if fvals.size else None,
                "bad_fraction_sum_tile_count": bad,
            }

        total_root_by_class = np.ma.sum(root_depth, axis=1).filled(np.nan)
        shallow_by_class = np.ma.array(root_fract[:, 0]).filled(np.nan)
        cv_for_argmax = np.where(cv > args.cv_threshold, cv, -1.0)
        dominant = np.argmax(cv_for_argmax, axis=0)
        any_veg = np.max(cv_for_argmax, axis=0) >= 0
        yy, xx = np.indices(active.shape)
        dominant_shallow = shallow_by_class[dominant, yy, xx]
        dominant_total_depth = total_root_by_class[dominant, yy, xx]
        dominant_shallow[~active | ~any_veg] = np.nan
        dominant_total_depth[~active | ~any_veg] = np.nan
        conflict = active & any_veg & (dominant_total_depth > soil_depth + 1e-6)

        report["checks"] = {
            "active_cell_count": int(active.sum()),
            "negative_value_count": negative_values,
            "bad_fraction_sum_tile_count": bad_fraction_tiles,
            "root_deeper_than_soil_cell_count": int(conflict.sum()),
            "root_deeper_than_soil_fraction_of_active": float(conflict.sum() / active.sum()),
            "classes": class_checks,
        }

        maps = [
            (dominant_shallow, "global_dominant_vegetation_shallow_root_fraction.png", "Root-A shallow-root fraction of dominant vegetation", "fraction", "viridis"),
            (dominant_total_depth, "global_dominant_vegetation_total_root_depth_m.png", "Root-A total root depth of dominant vegetation", "m", "YlGn"),
            (conflict.astype(float), "global_root_depth_exceeds_soil_profile.png", "Cells where Root-A depth exceeds soil profile", "flag", "Reds"),
        ]
        for data, filename, title, label, cmap in maps:
            path = output_dir / filename
            plot_map(data, lon, lat, path, title, label, cmap=cmap)
            report["figures"].append(str(path.resolve()))
        for region, extent in REGIONS.items():
            path = output_dir / f"region_{region}_dominant_vegetation_shallow_root_fraction.png"
            plot_map(
                dominant_shallow,
                lon,
                lat,
                path,
                f"Root-A dominant-vegetation shallow-root fraction: {region}",
                "fraction",
                extent=extent,
            )
            report["figures"].append(str(path.resolve()))

    report["sha256"] = {"root": sha256(root_path), "parameter_reference": sha256(parameter_path)}
    manifest_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if report["checks"]["negative_value_count"] or report["checks"]["bad_fraction_sum_tile_count"]:
        raise SystemExit("Root-A QA failed; inspect manifest")


if __name__ == "__main__":
    main()

