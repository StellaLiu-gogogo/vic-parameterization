#!/usr/bin/env python3
"""Map selected breach combinations against the regional baseline."""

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


DEFAULT_CASES = ("balanced_250", "aggressive_500", "min_dist_250")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--regions", type=Path, required=True)
    parser.add_argument("--work-root", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--cases", nargs="+", default=list(DEFAULT_CASES))
    return parser.parse_args()


def read_core(path: Path, region: dict[str, str]) -> tuple[np.ma.MaskedArray, list[float]]:
    bounds = (
        float(region["core_west"]),
        float(region["core_south"]),
        float(region["core_east"]),
        float(region["core_north"]),
    )
    with rasterio.open(path) as src:
        window = from_bounds(*bounds, transform=src.transform)
        window = window.round_offsets().round_lengths()
        values = src.read(1, window=window, masked=True)
        actual = rasterio.windows.bounds(window, src.transform)
    return values, [actual[0], actual[2], actual[1], actual[3]]


def main() -> None:
    args = parse_args()
    with args.regions.open(encoding="utf-8", newline="") as stream:
        regions = list(csv.DictReader(stream))
    flow_cmap = ListedColormap(["#eeeeee", "#d73027"])
    flow_norm = BoundaryNorm([-0.5, 0.5, 1.5], flow_cmap.N)

    for region in regions:
        name = region["region"]
        output = args.output_dir / f"breach_combinations_{name}.png"
        if output.exists():
            raise FileExistsError(f"refusing to overwrite {output}")
        baseline_dem, extent = read_core(
            args.work_root / "baseline" / name / "breached_dem.tif", region
        )
        baseline_flow, flow_extent = read_core(
            args.work_root / "baseline" / name / "flowdir.tif", region
        )
        if extent != flow_extent:
            raise ValueError(f"DEM/flow extents differ for {name}")

        differences: list[np.ma.MaskedArray] = []
        flow_changes: list[np.ndarray] = []
        for case in args.cases:
            candidate_dem, candidate_extent = read_core(
                args.work_root / case / name / "breached_dem.tif", region
            )
            candidate_flow, candidate_flow_extent = read_core(
                args.work_root / case / name / "flowdir.tif", region
            )
            if candidate_extent != extent or candidate_flow_extent != extent:
                raise ValueError(f"candidate extent differs for {case}/{name}")
            differences.append(candidate_dem - baseline_dem)
            common = ~np.ma.getmaskarray(candidate_flow) & ~np.ma.getmaskarray(
                baseline_flow
            )
            changed = np.zeros(candidate_flow.shape, dtype=np.uint8)
            changed[common] = (
                np.asarray(candidate_flow)[common] != np.asarray(baseline_flow)[common]
            )
            flow_changes.append(changed)

        finite_abs = np.concatenate(
            [np.abs(delta.compressed()) for delta in differences if delta.count()]
        )
        color_limit = max(1.0, float(np.nanpercentile(finite_abs, 99.0)))
        dem_norm = TwoSlopeNorm(vmin=-color_limit, vcenter=0.0, vmax=color_limit)
        fig, axes = plt.subplots(
            len(args.cases),
            2,
            figsize=(13, 3.7 * len(args.cases)),
            subplot_kw={"projection": ccrs.PlateCarree()},
            constrained_layout=True,
        )
        for row, (case, delta, changed) in enumerate(
            zip(args.cases, differences, flow_changes, strict=True)
        ):
            dem_image = axes[row, 0].imshow(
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
                cmap=flow_cmap,
                norm=flow_norm,
                transform=ccrs.PlateCarree(),
            )
            axes[row, 0].set_title(
                f"{case}: breached DEM minus baseline (m; 99% ±{color_limit:.1f})"
            )
            axes[row, 1].set_title(
                f"{case}: D8 changed ({100 * changed.mean():.2f}% of window)"
            )
            for ax in axes[row]:
                ax.set_extent(extent, crs=ccrs.PlateCarree())
                ax.coastlines(linewidth=0.6)
                ax.gridlines(draw_labels=True, linewidth=0.25, alpha=0.45)
        fig.colorbar(
            dem_image,
            ax=axes[:, 0],
            orientation="horizontal",
            shrink=0.7,
            pad=0.04,
            label="Elevation difference from baseline (m)",
        )
        fig.suptitle(
            f"{name.replace('_', ' ').title()} breach-combination sensitivity\n"
            "Rectangular core window; red D8 pixels differ from baseline"
        )
        output.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(output, dpi=180)
        plt.close(fig)


if __name__ == "__main__":
    main()
