#!/usr/bin/env python3
"""Create global and regional maps for final breach candidates."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

import cartopy.crs as ccrs
import matplotlib.pyplot as plt
from matplotlib.colors import BoundaryNorm, ListedColormap, TwoSlopeNorm
import numpy as np
import rasterio
from rasterio.windows import from_bounds


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline-dem", type=Path, required=True)
    parser.add_argument("--baseline-flow", type=Path, required=True)
    parser.add_argument("--regions", type=Path, required=True)
    parser.add_argument(
        "--candidate", action="append", nargs=3, metavar=("NAME", "DEM", "FLOW")
    )
    parser.add_argument("--output-dir", type=Path, required=True)
    return parser.parse_args()


def read_full(path: Path) -> tuple[np.ma.MaskedArray, list[float]]:
    with rasterio.open(path) as src:
        values = src.read(1, masked=True)
        bounds = src.bounds
    return values, [bounds.left, bounds.right, bounds.bottom, bounds.top]


def read_window(
    path: Path, bounds: tuple[float, float, float, float]
) -> tuple[np.ma.MaskedArray, list[float]]:
    with rasterio.open(path) as src:
        window = from_bounds(*bounds, transform=src.transform)
        window = window.round_offsets().round_lengths()
        values = src.read(1, window=window, masked=True)
        actual = rasterio.windows.bounds(window, src.transform)
    return values, [actual[0], actual[2], actual[1], actual[3]]


def plot_comparison(
    baseline_dem: np.ma.MaskedArray,
    baseline_flow: np.ma.MaskedArray,
    candidates: list[tuple[str, np.ma.MaskedArray, np.ma.MaskedArray]],
    extent: list[float],
    title: str,
    output: Path,
) -> None:
    deltas = [dem - baseline_dem for _, dem, _ in candidates]
    finite_abs = np.concatenate(
        [np.abs(delta.compressed()) for delta in deltas if delta.count()]
    )
    limit = max(0.1, float(np.percentile(finite_abs, 99.5)))
    dem_norm = TwoSlopeNorm(vmin=-limit, vcenter=0.0, vmax=limit)
    change_cmap = ListedColormap(["#eeeeee", "#d73027"])
    change_norm = BoundaryNorm([-0.5, 0.5, 1.5], change_cmap.N)
    fig, axes = plt.subplots(
        len(candidates),
        2,
        figsize=(14, 4.0 * len(candidates)),
        subplot_kw={"projection": ccrs.PlateCarree()},
        constrained_layout=True,
    )
    if len(candidates) == 1:
        axes = axes[np.newaxis, :]
    for row, ((name, _, flow), delta) in enumerate(zip(candidates, deltas, strict=True)):
        common = ~np.ma.getmaskarray(flow) & ~np.ma.getmaskarray(baseline_flow)
        changed = np.zeros(flow.shape, dtype=np.uint8)
        changed[common] = (
            np.asarray(flow)[common] != np.asarray(baseline_flow)[common]
        )
        changed_fraction = float(changed[common].mean()) if common.any() else 0.0
        image = axes[row, 0].imshow(
            delta,
            origin="upper",
            extent=extent,
            interpolation="nearest",
            cmap="RdBu_r",
            norm=dem_norm,
            transform=ccrs.PlateCarree(),
        )
        axes[row, 1].imshow(
            changed,
            origin="upper",
            extent=extent,
            interpolation="nearest",
            cmap=change_cmap,
            norm=change_norm,
            transform=ccrs.PlateCarree(),
        )
        axes[row, 0].set_title(
            f"{name}: breached DEM − baseline (99.5% ±{limit:.2f} m)"
        )
        axes[row, 1].set_title(
            f"{name}: D8 differs from baseline "
            f"({100 * changed_fraction:.3f}% of valid cells)"
        )
        for ax in axes[row]:
            ax.set_extent(extent, ccrs.PlateCarree())
            ax.coastlines(linewidth=0.5)
            ax.gridlines(draw_labels=True, linewidth=0.2, alpha=0.4)
    fig.colorbar(
        image,
        ax=axes[:, 0],
        orientation="horizontal",
        shrink=0.7,
        pad=0.04,
        label="Elevation difference from baseline (m)",
    )
    fig.suptitle(title)
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=180)
    plt.close(fig)


def main() -> None:
    args = parse_args()
    candidates = [
        (name, Path(dem), Path(flow)) for name, dem, flow in args.candidate or []
    ]
    if not candidates:
        raise ValueError("at least one --candidate is required")
    planned = [args.output_dir / "global_breach_candidates.png"]
    with args.regions.open(encoding="utf-8", newline="") as stream:
        regions = list(csv.DictReader(stream))
    planned.extend(
        args.output_dir / f"global_breach_candidates_{region['region']}.png"
        for region in regions
    )
    existing = [path for path in planned if path.exists()]
    if existing:
        raise FileExistsError(f"refusing to overwrite {existing[0]}")

    baseline_dem, extent = read_full(args.baseline_dem)
    baseline_flow, flow_extent = read_full(args.baseline_flow)
    if extent != flow_extent:
        raise ValueError("baseline DEM and flow extents differ")
    global_candidates = []
    for name, dem_path, flow_path in candidates:
        dem, dem_extent = read_full(dem_path)
        flow, candidate_flow_extent = read_full(flow_path)
        if dem_extent != extent or candidate_flow_extent != extent:
            raise ValueError(f"global extent differs for {name}")
        global_candidates.append((name, dem, flow))
    plot_comparison(
        baseline_dem,
        baseline_flow,
        global_candidates,
        extent,
        "Global breach candidates relative to strict baseline",
        planned[0],
    )

    for region, output in zip(regions, planned[1:], strict=True):
        bounds = (
            float(region["core_west"]),
            float(region["core_south"]),
            float(region["core_east"]),
            float(region["core_north"]),
        )
        region_dem, region_extent = read_window(args.baseline_dem, bounds)
        region_flow, _ = read_window(args.baseline_flow, bounds)
        region_candidates = []
        for name, dem_path, flow_path in candidates:
            dem, _ = read_window(dem_path, bounds)
            flow, _ = read_window(flow_path, bounds)
            region_candidates.append((name, dem, flow))
        plot_comparison(
            region_dem,
            region_flow,
            region_candidates,
            region_extent,
            f"{region['region'].replace('_', ' ').title()} global-candidate QA",
            output,
        )


if __name__ == "__main__":
    main()
