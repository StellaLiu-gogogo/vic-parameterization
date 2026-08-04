#!/usr/bin/env python3
"""Plot fair GRDC topology-validation results and summarize scale effects."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cartopy.crs as ccrs
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


SCALE_BINS = [0, 1_000, 10_000, 100_000, np.inf]
SCALE_LABELS = ["<1k", "1k-10k", "10k-100k", ">=100k"]


def stats(values: pd.Series) -> dict:
    values = values.dropna().to_numpy(dtype=float)
    return {
        "n": int(values.size),
        "median": float(np.median(values)) if values.size else None,
        "p75": float(np.quantile(values, 0.75)) if values.size else None,
        "p90": float(np.quantile(values, 0.90)) if values.size else None,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-dir", type=Path, required=True)
    parser.add_argument("--threshold", default="100p0")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    if args.output_dir.exists() or args.report.exists():
        raise FileExistsError("refusing to overwrite GRDC plot outputs")
    args.output_dir.mkdir(parents=True)
    frames = []
    for path in sorted(args.input_dir.glob(f"grdc_*_threshold_{args.threshold}km2.csv")):
        frame = pd.read_csv(path)
        frames.append(frame)
    if not frames:
        raise FileNotFoundError("no GRDC candidate CSV files")
    data = pd.concat(frames, ignore_index=True)
    candidates = data["candidate"].drop_duplicates().tolist()
    data["scale"] = pd.cut(
        data["area"], SCALE_BINS, labels=SCALE_LABELS, right=False
    )

    fig, axes = plt.subplots(
        2, 2, figsize=(16, 8.5), subplot_kw={"projection": ccrs.Robinson()},
        constrained_layout=True,
    )
    for ax, candidate in zip(axes.flat, candidates, strict=True):
        frame = data[data["candidate"] == candidate]
        color = np.log10(np.maximum(frame["nearest_absolute_relative_area_error"], 1e-3))
        scatter = ax.scatter(
            frame["long"], frame["lat"], c=color, s=5, cmap="RdYlBu_r",
            vmin=-2, vmax=1, transform=ccrs.PlateCarree(), rasterized=True,
        )
        ax.set_global()
        ax.coastlines(linewidth=0.4)
        ax.set_title(candidate.replace("_", " ").title())
    cbar = fig.colorbar(scatter, ax=axes, orientation="horizontal", shrink=0.55, pad=0.04)
    cbar.set_label("log10 absolute relative upstream-area error at nearest stream cell")
    fig.suptitle("GRDC structural validation, fixed 100 km2 stream threshold")
    fig.savefig(args.output_dir / "grdc_global_nearest_stream_area_error_4routes.png", dpi=200)
    plt.close(fig)

    grouped_rows = []
    for (candidate, scale), frame in data.groupby(["candidate", "scale"], observed=True):
        grouped_rows.append({
            "candidate": candidate,
            "basin_scale_km2": str(scale),
            "area_error": stats(frame["nearest_absolute_relative_area_error"]),
            "nearest_distance_km": stats(frame["nearest_distance_km"]),
        })
    grouped = pd.DataFrame(
        [{"candidate": row["candidate"], "basin_scale_km2": row["basin_scale_km2"],
          "n": row["area_error"]["n"], "area_error_median": row["area_error"]["median"],
          "area_error_p75": row["area_error"]["p75"], "area_error_p90": row["area_error"]["p90"],
          "distance_median_km": row["nearest_distance_km"]["median"]} for row in grouped_rows]
    )
    grouped.to_csv(args.output_dir / "grdc_performance_by_basin_scale.csv", index=False)

    large = data[data["area"] >= 10_000].copy()
    anomalies = large.sort_values(
        ["nearest_absolute_relative_area_error", "candidate"], ascending=[False, True]
    ).groupby("candidate", group_keys=False).head(50)
    anomaly_columns = [
        "candidate", "grdc_no", "river", "station", "country", "lat", "long", "area",
        "nearest_distance_km", "nearest_modeled_area_km2", "nearest_relative_area_error",
        "nearest_absolute_relative_area_error",
    ]
    anomalies[anomaly_columns].to_csv(
        args.output_dir / "grdc_large_basin_top50_anomalies_by_route.csv", index=False
    )
    report = {
        "threshold_km2": float(args.threshold.replace("p", ".")),
        "station_count": int(data["grdc_no"].nunique()),
        "grouped_statistics": grouped_rows,
        "anomaly_rule": "top 50 absolute relative area errors per route among GRDC area >= 10000 km2",
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
