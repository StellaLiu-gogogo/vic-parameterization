#!/usr/bin/env python3
"""Exact global Root-A/Root-B audit plus Cartopy decision maps."""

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
    "tibetan_plateau": (72, 106, 25, 41),
}
CLASS_NAMES = [
    "evergreen_needleleaf_forest", "evergreen_broadleaf_forest",
    "deciduous_needleleaf_forest", "deciduous_broadleaf_forest", "mixed_forest",
    "closed_shrublands", "open_shrublands", "woody_savannas", "savannas",
    "grasslands", "permanent_wetlands_empty", "croplands", "urban_provisional",
    "barren_vic_bare_tile",
]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(16 * 1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def stats(values) -> dict:
    values = np.asarray(values, dtype="f8")
    values = values[np.isfinite(values)]
    if not values.size:
        return {"count": 0, "min": None, "p05": None, "median": None, "mean": None, "p95": None, "max": None}
    q = np.percentile(values, [0, 5, 50, 95, 100])
    return {
        "count": int(values.size), "min": float(q[0]), "p05": float(q[1]),
        "median": float(q[2]), "mean": float(values.mean()), "p95": float(q[3]),
        "max": float(q[4]),
    }


def plot_map(data, lon, lat, path: Path, title: str, label: str, *, extent=None, cmap="viridis", vmin=None, vmax=None):
    projection = ccrs.Robinson() if extent is None else ccrs.PlateCarree()
    fig = plt.figure(figsize=(14, 6.7))
    ax = plt.axes(projection=projection)
    if extent is None:
        ax.set_global()
        stride = 2
        shown = data[::stride, ::stride]
        shown_lon, shown_lat = lon[::stride], lat[::stride]
    else:
        ax.set_extent(extent, crs=ccrs.PlateCarree())
        shown, shown_lon, shown_lat = data, lon, lat
    mesh = ax.pcolormesh(shown_lon, shown_lat, shown, transform=ccrs.PlateCarree(), shading="auto", cmap=cmap, vmin=vmin, vmax=vmax)
    ax.coastlines(linewidth=0.45)
    ax.set_title(title)
    cbar = fig.colorbar(mesh, ax=ax, orientation="horizontal", pad=0.055, shrink=0.82)
    cbar.set_label(label)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=180, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root-a", required=True)
    parser.add_argument("--root-b", required=True)
    parser.add_argument("--soil", required=True)
    parser.add_argument("--vegetation", required=True, help="Bundle-ready static Cv/Nveg component")
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--cv-threshold", type=float, default=0.0)
    args = parser.parse_args()

    paths = {name: Path(value) for name, value in {
        "root_a": args.root_a, "root_b": args.root_b, "soil": args.soil,
        "vegetation": args.vegetation,
    }.items()}
    output_dir, manifest = Path(args.output_dir), Path(args.manifest)
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest.parent.mkdir(parents=True, exist_ok=True)
    report = {"schema_version": 1, "status": "failed_until_all_gates_pass", "inputs": {k: str(v.resolve()) for k, v in paths.items()}, "classes": {}, "figures": []}

    with netCDF4.Dataset(paths["root_a"]) as root_a, netCDF4.Dataset(paths["root_b"]) as root_b, netCDF4.Dataset(paths["soil"]) as soil, netCDF4.Dataset(paths["vegetation"]) as vegetation:
        lon, lat = np.asarray(soil["lon"][:]), np.asarray(soil["lat"][:])
        active = np.ma.filled(soil["run_cell"][:], 0).astype(bool)
        cv = np.ma.filled(vegetation["Cv"][:], np.nan)
        soil_total = np.ma.filled(soil["depth"][:], np.nan).sum(axis=0)
        closure_bad = active & ~np.isclose(np.nansum(cv, axis=0), 1.0, atol=1e-5)
        dominant = np.argmax(np.nan_to_num(cv, nan=-1.0), axis=0)
        yy, xx = np.indices(active.shape)

        dominant_a_shallow = np.full(active.shape, np.nan, dtype="f4")
        dominant_b_shallow = np.full(active.shape, np.nan, dtype="f4")
        dominant_b_below = np.full(active.shape, np.nan, dtype="f4")
        dominant_a_depth = np.full(active.shape, np.nan, dtype="f4")
        total_bad_a = total_bad_b = negative_count = 0
        class_diff_fields = {}
        for klass in range(14):
            present = active & (cv[klass] > args.cv_threshold)
            a_depth = np.ma.filled(root_a["root_depth"][klass], np.nan)
            a_fract = np.ma.filled(root_a["root_fract"][klass], np.nan)
            b_depth = np.ma.filled(root_b["root_depth"][klass], np.nan)
            b_fract = np.ma.filled(root_b["root_fract"][klass], np.nan)
            accessible = np.ma.filled(root_b["root_fraction_accessible_in_soil"][klass], np.nan)
            below = np.ma.filled(root_b["root_fraction_below_soil"][klass], np.nan)
            expected = 0.0 if klass in (10, 13) else 1.0
            a_sum, b_sum = np.nansum(a_fract, axis=0), np.nansum(b_fract, axis=0)
            bad_a = present & ~np.isclose(a_sum, expected, atol=1e-6)
            bad_b = present & ~np.isclose(b_sum, expected, atol=1e-6)
            total_bad_a += int(bad_a.sum()); total_bad_b += int(bad_b.sum())
            negative_count += int(np.count_nonzero(a_fract[:, present] < 0) + np.count_nonzero(b_fract[:, present] < 0))
            root_a_exceeds = present & (np.nansum(a_depth, axis=0) > soil_total + 1e-6)
            report["classes"][str(klass + 1)] = {
                "name": CLASS_NAMES[klass], "present_tile_count": int(present.sum()),
                "root_a_fraction_sum_bad": int(bad_a.sum()), "root_b_fraction_sum_bad": int(bad_b.sum()),
                "root_a_depth_exceeds_soil_count": int(root_a_exceeds.sum()),
                "root_a_layer_fractions": [stats(a_fract[layer][present]) for layer in range(3)],
                "root_b_layer_fractions": [stats(b_fract[layer][present]) for layer in range(3)],
                "root_b_minus_a_layer_fractions": [stats((b_fract[layer] - a_fract[layer])[present]) for layer in range(3)],
                "root_b_accessible_fraction": stats(accessible[present]),
                "root_b_below_soil_fraction": stats(below[present]),
            }
            select = active & (dominant == klass)
            dominant_a_shallow[select] = a_fract[0][select]
            dominant_b_shallow[select] = b_fract[0][select]
            dominant_b_below[select] = below[select]
            dominant_a_depth[select] = np.nansum(a_depth, axis=0)[select]
            if klass not in (10, 13):
                class_diff_fields[klass] = np.where(present, b_fract[0] - a_fract[0], np.nan).astype("f4")

        root_a_exceeds = active & (dominant_a_depth > soil_total + 1e-6)
        diff = dominant_b_shallow - dominant_a_shallow
        report["global_checks"] = {
            "active_cells": int(active.sum()), "cv_closure_bad_cells": int(closure_bad.sum()),
            "negative_root_value_count": negative_count,
            "root_a_fraction_sum_bad_tiles": total_bad_a, "root_b_fraction_sum_bad_tiles": total_bad_b,
            "root_a_dominant_depth_exceeds_soil_cells": int(root_a_exceeds.sum()),
            "root_a_dominant_depth_exceeds_soil_fraction": float(root_a_exceeds.sum() / active.sum()),
            "dominant_root_b_minus_a_shallow_fraction": stats(diff[active]),
            "dominant_root_b_below_soil_fraction": stats(dominant_b_below[active]),
        }

        maps = [
            (dominant_a_shallow, "global_root-a_dominant-tile_layer1-root-fraction.png", "Root-A | dominant VIC14 tile | soil layer 1 root fraction | global", "fraction", "viridis", 0, 1),
            (dominant_b_shallow, "global_root-b-zeng2001_dominant-tile_layer1-root-fraction.png", "Root-B Zeng (2001) | dominant VIC14 tile | soil layer 1 root fraction | global", "fraction", "viridis", 0, 1),
            (diff, "global_root-b-minus-root-a_dominant-tile_layer1-root-fraction.png", "Root-B minus Root-A | dominant VIC14 tile | soil layer 1 root fraction | global", "fraction difference", "RdBu_r", -0.5, 0.5),
            (dominant_b_below, "global_root-b-zeng2001_dominant-tile_root-fraction-below-soil.png", "Root-B Zeng (2001) | dominant VIC14 tile | ecological root fraction below VIC soil", "fraction", "magma", 0, 0.5),
            (root_a_exceeds.astype(float), "global_root-a_dominant-tile_depth-exceeds-soil.png", "Root-A | dominant VIC14 tile | prescribed root depth exceeds final soil profile", "flag", "Reds", 0, 1),
        ]
        for data, name, title, label, cmap, vmin, vmax in maps:
            path = output_dir / "global" / name
            plot_map(data, lon, lat, path, title, label, cmap=cmap, vmin=vmin, vmax=vmax)
            report["figures"].append(str(path.resolve()))
        for klass, field in class_diff_fields.items():
            path = output_dir / "by_vegetation_class" / f"global_veg-class-{klass+1:02d}_{CLASS_NAMES[klass]}_root-b-minus-root-a_layer1-root-fraction.png"
            plot_map(field, lon, lat, path, f"Root-B minus Root-A | VIC class {klass+1:02d} {CLASS_NAMES[klass]} | layer 1 | global", "fraction difference", cmap="RdBu_r", vmin=-0.5, vmax=0.5)
            report["figures"].append(str(path.resolve()))
        for region, extent in REGIONS.items():
            path = output_dir / "regional" / f"region-{region}_root-b-minus-root-a_dominant-tile_layer1-root-fraction.png"
            plot_map(diff, lon, lat, path, f"Root-B minus Root-A | dominant tile | layer 1 | {region}", "fraction difference", extent=extent, cmap="RdBu_r", vmin=-0.5, vmax=0.5)
            report["figures"].append(str(path.resolve()))

    report["sha256"] = {name: sha256(path) for name, path in paths.items()}
    gates = report["global_checks"]
    passed = gates["cv_closure_bad_cells"] == 0 and gates["negative_root_value_count"] == 0 and gates["root_a_fraction_sum_bad_tiles"] == 0 and gates["root_b_fraction_sum_bad_tiles"] == 0
    report["status"] = "passed_numerical_qa_scientific_choice_pending" if passed else "failed"
    manifest.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if not passed:
        raise SystemExit("Root A/B numerical QA failed; inspect manifest")


if __name__ == "__main__":
    main()
