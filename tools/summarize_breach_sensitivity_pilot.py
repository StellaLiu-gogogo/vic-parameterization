#!/usr/bin/env python3
"""Summarize all Whitebox breach pilot cases against the regional baseline."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import rasterio
from rasterio.windows import from_bounds


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--regions", type=Path, required=True)
    parser.add_argument("--report-root", type=Path, required=True)
    parser.add_argument("--work-root", type=Path, required=True)
    parser.add_argument("--output-csv", type=Path, required=True)
    parser.add_argument("--output-json", type=Path, required=True)
    parser.add_argument("--output-figure", type=Path, required=True)
    return parser.parse_args()


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def read_core_flow(path: Path, region: dict[str, str]) -> np.ndarray:
    bounds = (
        float(region["core_west"]),
        float(region["core_south"]),
        float(region["core_east"]),
        float(region["core_north"]),
    )
    with rasterio.open(path) as src:
        window = from_bounds(*bounds, transform=src.transform)
        window = window.round_offsets().round_lengths()
        return src.read(1, window=window, masked=True)


def main() -> None:
    args = parse_args()
    for output in (args.output_csv, args.output_json, args.output_figure):
        if output.exists():
            raise FileExistsError(f"refusing to overwrite {output}")
    cases = read_csv(args.cases)
    regions = read_csv(args.regions)
    rows: list[dict[str, object]] = []
    missing: list[str] = []

    for region in regions:
        region_name = region["region"]
        baseline_flow_path = (
            args.work_root / "baseline" / region_name / "flowdir.tif"
        )
        if not baseline_flow_path.exists():
            missing.append(str(baseline_flow_path))
            continue
        baseline_flow = read_core_flow(baseline_flow_path, region)
        for case in cases:
            case_id = case["case_id"]
            report_path = args.report_root / case_id / f"{region_name}.json"
            flow_path = args.work_root / case_id / region_name / "flowdir.tif"
            if not report_path.exists() or not flow_path.exists():
                missing.extend(
                    str(path)
                    for path in (report_path, flow_path)
                    if not path.exists()
                )
                continue
            report = json.loads(report_path.read_text(encoding="utf-8"))
            flow = read_core_flow(flow_path, region)
            if flow.shape != baseline_flow.shape:
                raise ValueError(f"flow shapes differ for {case_id}/{region_name}")
            common = ~np.ma.getmaskarray(flow) & ~np.ma.getmaskarray(baseline_flow)
            changed = np.asarray(flow)[common] != np.asarray(baseline_flow)[common]
            rows.append(
                {
                    "case_id": case_id,
                    "changed_factor": case["changed_factor"],
                    "region": region_name,
                    "valid_core_cells": report["valid_core_cells"],
                    "dem_changed_fraction": report["dem_changed_fraction"],
                    "dem_mean_absolute_change_m": report["dem_delta_m"][
                        "mean_absolute"
                    ],
                    "dem_min_change_m": report["dem_delta_m"]["minimum"],
                    "dem_max_change_m": report["dem_delta_m"]["maximum"],
                    "lowered_cells": report["lowered_cells"],
                    "raised_cells": report["raised_cells"],
                    "zero_direction_cells": report["zero_direction_cells"],
                    "flowdir_changed_from_baseline_cells": int(changed.sum()),
                    "flowdir_changed_from_baseline_fraction": float(
                        changed.mean() if changed.size else 0.0
                    ),
                }
            )
    if missing:
        raise FileNotFoundError(
            f"{len(missing)} required pilot outputs are missing; first: {missing[0]}"
        )

    args.output_csv.parent.mkdir(parents=True, exist_ok=True)
    with args.output_csv.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    case_summary = {}
    for case in cases:
        selected = [row for row in rows if row["case_id"] == case["case_id"]]
        case_summary[case["case_id"]] = {
            "changed_factor": case["changed_factor"],
            "regions": len(selected),
            "mean_dem_changed_fraction": float(
                np.mean([row["dem_changed_fraction"] for row in selected])
            ),
            "mean_dem_absolute_change_m": float(
                np.mean([row["dem_mean_absolute_change_m"] for row in selected])
            ),
            "mean_flowdir_changed_from_baseline_fraction": float(
                np.mean(
                    [
                        row["flowdir_changed_from_baseline_fraction"]
                        for row in selected
                    ]
                )
            ),
            "total_zero_direction_cells": int(
                sum(row["zero_direction_cells"] for row in selected)
            ),
        }
    args.output_json.write_text(
        json.dumps(case_summary, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    labels = [case["case_id"] for case in cases]
    dem_change = [
        case_summary[label]["mean_dem_absolute_change_m"] for label in labels
    ]
    flow_change = [
        case_summary[label]["mean_flowdir_changed_from_baseline_fraction"]
        for label in labels
    ]
    outlets = [
        case_summary[label]["total_zero_direction_cells"] for label in labels
    ]
    fig, axes = plt.subplots(3, 1, figsize=(13, 10), constrained_layout=True)
    axes[0].bar(labels, dem_change)
    axes[0].set_ylabel("Mean |DEM change| (m)")
    axes[1].bar(labels, flow_change)
    axes[1].set_ylabel("Flow-direction change\nfrom baseline")
    axes[2].bar(labels, outlets)
    axes[2].set_ylabel("Zero-direction cells\n(sum over regions)")
    for ax in axes:
        ax.tick_params(axis="x", rotation=45)
        ax.grid(axis="y", linewidth=0.3, alpha=0.5)
    fig.suptitle("Whitebox breach-sensitivity pilot summary")
    args.output_figure.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.output_figure, dpi=180)
    plt.close(fig)


if __name__ == "__main__":
    main()
