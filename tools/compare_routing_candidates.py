#!/usr/bin/env python3
"""Compare two VIC routing candidates on one canonical grid."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cartopy.crs as ccrs
import matplotlib.pyplot as plt
import netCDF4
import numpy as np


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--route-a", type=Path, required=True)
    parser.add_argument("--route-b", type=Path, required=True)
    parser.add_argument("--label-a", default="route_a")
    parser.add_argument("--label-b", default="route_b")
    parser.add_argument("--output-json", type=Path, required=True)
    parser.add_argument("--output-figure", type=Path, required=True)
    return parser.parse_args()


def read_route(path: Path) -> dict[str, np.ndarray]:
    with netCDF4.Dataset(path) as ds:
        required = ("lat", "lon", "downstream_id", "downstream")
        missing = [name for name in required if name not in ds.variables]
        if missing:
            raise ValueError(f"{path} is missing variables: {missing}")
        result = {
            "lat": np.asarray(ds["lat"][:], dtype=np.float64),
            "lon": np.asarray(ds["lon"][:], dtype=np.float64),
            "id": np.ma.filled(ds["downstream_id"][:], -1).astype(np.int64),
            "downstream": np.ma.filled(ds["downstream"][:], -1).astype(np.int64),
        }
        for name in ("cell_area", "cell_dist", "slope", "tp"):
            if name in ds.variables:
                result[name] = np.ma.filled(ds[name][:], np.nan).astype(np.float64)
        return result


def numeric_summary(values: np.ndarray, active: np.ndarray) -> dict[str, float]:
    selected = values[active & np.isfinite(values)]
    if selected.size == 0:
        return {}
    return {
        "minimum": float(selected.min()),
        "median": float(np.percentile(selected, 50)),
        "p95": float(np.percentile(selected, 95)),
        "p99": float(np.percentile(selected, 99)),
        "maximum": float(selected.max()),
    }


def main() -> None:
    args = parse_args()
    for output in (args.output_json, args.output_figure):
        if output.exists():
            raise FileExistsError(f"refusing to overwrite {output}")

    a = read_route(args.route_a)
    b = read_route(args.route_b)
    if not np.array_equal(a["lat"], b["lat"]) or not np.array_equal(
        a["lon"], b["lon"]
    ):
        raise ValueError("candidate coordinates differ")
    if a["id"].shape != b["id"].shape:
        raise ValueError("candidate grid shapes differ")

    active_a = a["id"] > 0
    active_b = b["id"] > 0
    common = active_a & active_b
    outlet_a = active_a & (a["id"] == a["downstream"])
    outlet_b = active_b & (b["id"] == b["downstream"])
    link_equal = common & (a["downstream"] == b["downstream"])
    disagreement = common & ~link_equal

    report: dict[str, object] = {
        "status": "pass",
        "route_a": str(args.route_a.resolve()),
        "route_b": str(args.route_b.resolve()),
        "label_a": args.label_a,
        "label_b": args.label_b,
        "grid_shape": list(a["id"].shape),
        "active_cells_a": int(active_a.sum()),
        "active_cells_b": int(active_b.sum()),
        "active_only_a": int((active_a & ~active_b).sum()),
        "active_only_b": int((active_b & ~active_a).sum()),
        "common_active_cells": int(common.sum()),
        "identical_downstream_links": int(link_equal.sum()),
        "different_downstream_links": int(disagreement.sum()),
        "link_agreement_fraction": (
            float(link_equal.sum() / common.sum()) if common.any() else None
        ),
        "outlets_a": int(outlet_a.sum()),
        "outlets_b": int(outlet_b.sum()),
        "outlets_shared": int((outlet_a & outlet_b).sum()),
    }
    for name in ("cell_area", "cell_dist", "slope", "tp"):
        if name in a:
            report[f"{name}_{args.label_a}"] = numeric_summary(a[name], active_a)
        if name in b:
            report[f"{name}_{args.label_b}"] = numeric_summary(b[name], active_b)
        if name in a and name in b:
            delta = b[name] - a[name]
            report[f"{name}_difference_{args.label_b}_minus_{args.label_a}"] = (
                numeric_summary(delta, common)
            )

    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    extent = [
        float(a["lon"].min()),
        float(a["lon"].max()),
        float(a["lat"].min()),
        float(a["lat"].max()),
    ]
    panels = (
        (active_a.astype(np.int8) - active_b.astype(np.int8), "Active mask: A − B"),
        (disagreement.astype(np.int8), "Different downstream link"),
        (outlet_a.astype(np.int8) + 2 * outlet_b.astype(np.int8), "Outlets: A=1, B=2"),
    )
    fig, axes = plt.subplots(
        3,
        1,
        figsize=(14, 11),
        subplot_kw={"projection": ccrs.PlateCarree()},
        constrained_layout=True,
    )
    for ax, (values, title) in zip(axes, panels):
        image = ax.imshow(
            values,
            origin="lower",
            extent=extent,
            transform=ccrs.PlateCarree(),
            interpolation="nearest",
            cmap="viridis",
        )
        ax.coastlines(linewidth=0.4)
        ax.set_global()
        ax.set_title(title)
        fig.colorbar(image, ax=ax, shrink=0.75)
    fig.suptitle(f"Routing comparison: {args.label_a} versus {args.label_b}")
    args.output_figure.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.output_figure, dpi=180)
    plt.close(fig)


if __name__ == "__main__":
    main()
