#!/usr/bin/env python3
"""Create categorical global and regional routing-comparison maps."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cartopy.crs as ccrs
import matplotlib.pyplot as plt
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.patches import Patch
import netCDF4
import numpy as np


REGIONS = {
    "amazon": (-82, -44, -22, 8),
    "congo": (8, 34, -14, 8),
    "nile": (20, 42, -5, 32),
    "mississippi": (-116, -75, 27, 50),
    "yangtze": (90, 123, 24, 36),
    "ganges_brahmaputra": (72, 96, 20, 32),
    "indus": (65, 82, 22, 38),
    "mekong": (94, 108, 8, 34),
    "danube": (7, 31, 42, 51),
    "murray_darling": (138, 153, -38, -24),
    "ob": (55, 90, 45, 70),
    "yenisei": (80, 115, 45, 75),
    "lena": (105, 145, 50, 74),
    "aral_caspian_endorheic": (45, 80, 35, 52),
    "great_lakes_st_lawrence": (-95, -58, 40, 53),
    "ganges_brahmaputra_delta": (86, 94, 20, 26),
}

DIRECTION_LABELS = {
    0: "inactive / either outlet",
    1: "same downstream",
    2: "different, turn ≤45°",
    3: "different, turn 45–90°",
    4: "different, turn >90°",
}
DIRECTION_COLORS = ["#d9d9d9", "#238b45", "#fee08b", "#fc8d59", "#d73027"]
OUTLET_LABELS = {
    0: "neither outlet",
    1: "strict only",
    2: "HydroSHEDS only",
    3: "both",
}
OUTLET_COLORS = ["#f0f0f0", "#2c7bb6", "#d7191c", "#252525"]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--strict", type=Path, required=True)
    parser.add_argument("--hydrosheds", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--output-json", type=Path, required=True)
    return parser.parse_args()


def read_topology(path: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    with netCDF4.Dataset(path) as ds:
        return (
            np.asarray(ds["lat"][:], dtype=np.float64),
            np.asarray(ds["lon"][:], dtype=np.float64),
            np.ma.filled(ds["downstream_id"][:], -1).astype(np.int64),
            np.ma.filled(ds["downstream"][:], -1).astype(np.int64),
        )


def classify_topology(
    ids_a: np.ndarray,
    downstream_a: np.ndarray,
    ids_b: np.ndarray,
    downstream_b: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Return direction-angle and outlet categorical grids."""
    if not (
        ids_a.shape
        == downstream_a.shape
        == ids_b.shape
        == downstream_b.shape
    ):
        raise ValueError("topology grids differ")
    nrows, ncols = ids_a.shape
    active = (ids_a > 0) & (ids_b > 0)
    outlet_a = active & (ids_a == downstream_a)
    outlet_b = active & (ids_b == downstream_b)
    outlet_class = np.zeros(ids_a.shape, dtype=np.uint8)
    outlet_class[outlet_a & ~outlet_b] = 1
    outlet_class[~outlet_a & outlet_b] = 2
    outlet_class[outlet_a & outlet_b] = 3

    direction_class = np.zeros(ids_a.shape, dtype=np.uint8)
    both_flow = active & ~outlet_a & ~outlet_b
    same = both_flow & (downstream_a == downstream_b)
    direction_class[same] = 1
    different = both_flow & ~same
    rows, cols = np.where(different)
    if rows.size:
        target_a = downstream_a[rows, cols] - 1
        target_b = downstream_b[rows, cols] - 1
        target_a_row, target_a_col = target_a // ncols, target_a % ncols
        target_b_row, target_b_col = target_b // ncols, target_b % ncols
        dra = target_a_row - rows
        drb = target_b_row - rows
        dca = target_a_col - cols
        dcb = target_b_col - cols
        dca = np.where(dca > ncols // 2, dca - ncols, dca)
        dca = np.where(dca < -ncols // 2, dca + ncols, dca)
        dcb = np.where(dcb > ncols // 2, dcb - ncols, dcb)
        dcb = np.where(dcb < -ncols // 2, dcb + ncols, dcb)
        dot = dra * drb + dca * dcb
        norm = np.hypot(dra, dca) * np.hypot(drb, dcb)
        cosine = np.clip(dot / norm, -1.0, 1.0)
        angle = np.degrees(np.arccos(cosine))
        classes = np.where(angle <= 45.0 + 1e-8, 2, np.where(angle <= 90.0 + 1e-8, 3, 4))
        direction_class[rows, cols] = classes.astype(np.uint8)
    return direction_class, outlet_class


def count_classes(values: np.ndarray, labels: dict[int, str]) -> dict[str, int]:
    return {
        labels[key]: int(np.count_nonzero(values == key))
        for key in sorted(labels)
    }


def categorical_legend(labels: dict[int, str], colors: list[str]) -> list[Patch]:
    return [
        Patch(facecolor=colors[key], edgecolor="none", label=labels[key])
        for key in sorted(labels)
    ]


def plot_pair(
    lat: np.ndarray,
    lon: np.ndarray,
    direction_class: np.ndarray,
    outlet_class: np.ndarray,
    extent: tuple[float, float, float, float],
    title: str,
    output: Path,
) -> None:
    lon_mask = (lon >= extent[0]) & (lon <= extent[1])
    lat_mask = (lat >= extent[2]) & (lat <= extent[3])
    row_indices = np.flatnonzero(lat_mask)
    col_indices = np.flatnonzero(lon_mask)
    if not row_indices.size or not col_indices.size:
        raise ValueError(f"empty extent for {title}")
    row_slice = slice(row_indices[0], row_indices[-1] + 1)
    col_slice = slice(col_indices[0], col_indices[-1] + 1)
    raster_extent = [
        float(lon[col_indices[0]]),
        float(lon[col_indices[-1]]),
        float(lat[row_indices[0]]),
        float(lat[row_indices[-1]]),
    ]

    fig, axes = plt.subplots(
        1,
        2,
        figsize=(15, 6),
        subplot_kw={"projection": ccrs.PlateCarree()},
        constrained_layout=True,
    )
    direction_cmap = ListedColormap(DIRECTION_COLORS)
    outlet_cmap = ListedColormap(OUTLET_COLORS)
    axes[0].imshow(
        direction_class[row_slice, col_slice],
        origin="lower",
        extent=raster_extent,
        interpolation="nearest",
        cmap=direction_cmap,
        norm=BoundaryNorm(np.arange(-0.5, 5.5), direction_cmap.N),
        transform=ccrs.PlateCarree(),
    )
    axes[1].imshow(
        outlet_class[row_slice, col_slice],
        origin="lower",
        extent=raster_extent,
        interpolation="nearest",
        cmap=outlet_cmap,
        norm=BoundaryNorm(np.arange(-0.5, 4.5), outlet_cmap.N),
        transform=ccrs.PlateCarree(),
    )
    for ax in axes:
        ax.set_extent(extent, crs=ccrs.PlateCarree())
        ax.coastlines(linewidth=0.6)
        ax.gridlines(draw_labels=True, linewidth=0.25, alpha=0.5)
    axes[0].set_title("Local downstream-direction difference")
    axes[1].set_title("Outlet classification")
    axes[0].legend(
        handles=categorical_legend(DIRECTION_LABELS, DIRECTION_COLORS),
        loc="lower left",
        fontsize=7,
        framealpha=0.9,
    )
    axes[1].legend(
        handles=categorical_legend(OUTLET_LABELS, OUTLET_COLORS),
        loc="lower left",
        fontsize=7,
        framealpha=0.9,
    )
    fig.suptitle(title)
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=180)
    plt.close(fig)


def main() -> None:
    args = parse_args()
    if args.output_json.exists():
        raise FileExistsError(f"refusing to overwrite {args.output_json}")
    lat_a, lon_a, ids_a, downstream_a = read_topology(args.strict)
    lat_b, lon_b, ids_b, downstream_b = read_topology(args.hydrosheds)
    if not np.array_equal(lat_a, lat_b) or not np.array_equal(lon_a, lon_b):
        raise ValueError("candidate coordinates differ")
    direction_class, outlet_class = classify_topology(
        ids_a, downstream_a, ids_b, downstream_b
    )

    reports: dict[str, object] = {}
    for name, extent in REGIONS.items():
        lat_mask = (lat_a >= extent[2]) & (lat_a <= extent[3])
        lon_mask = (lon_a >= extent[0]) & (lon_a <= extent[1])
        selection = np.ix_(lat_mask, lon_mask)
        reports[name] = {
            "extent": list(extent),
            "note": "rectangular diagnostic window, not a watershed polygon mask",
            "direction_classes": count_classes(
                direction_class[selection], DIRECTION_LABELS
            ),
            "outlet_classes": count_classes(
                outlet_class[selection], OUTLET_LABELS
            ),
        }
        plot_pair(
            lat_a,
            lon_a,
            direction_class,
            outlet_class,
            extent,
            name.replace("_", " ").title(),
            args.output_dir / f"routing_comparison_{name}.png",
        )

    reports["global"] = {
        "direction_classes": count_classes(direction_class, DIRECTION_LABELS),
        "outlet_classes": count_classes(outlet_class, OUTLET_LABELS),
    }
    plot_pair(
        lat_a,
        lon_a,
        direction_class,
        outlet_class,
        (-180, 180, -56, 84),
        "Global routing comparison",
        args.output_dir / "routing_comparison_global_categorical.png",
    )
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(
        json.dumps(reports, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
