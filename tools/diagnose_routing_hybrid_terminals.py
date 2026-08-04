#!/usr/bin/env python3
"""Classify and map terminals in the sink-fallback routing candidate."""

from __future__ import annotations

import argparse
import glob
import json
from pathlib import Path

import cartopy.crs as ccrs
import geopandas as gpd
import matplotlib.pyplot as plt
import netCDF4
import numpy as np
import pandas as pd


CLASS_NAMES = {
    1: "coastal_terminal",
    2: "endorheic_land_terminal",
    3: "endorheic_lake_terminal",
    4: "unresolved_external_lake_no_outlet",
    5: "unresolved_no_legal_native_d8",
    6: "fallback_reverted_cycle_unresolved",
    7: "coastal_mask_only_terminal",
    8: "other_unresolved_terminal",
}
COLORS = {
    1: "#238b45", 2: "#d95f0e", 3: "#756bb1", 4: "#3182bd",
    5: "#de2d26", 6: "#000000", 7: "#41ab5d", 8: "#969696",
}


def coastal_mask(active: np.ndarray) -> np.ndarray:
    """Return active cells adjacent to inactive cells using periodic longitude."""
    coast = np.zeros_like(active, dtype=bool)
    for row_offset in (-1, 0, 1):
        for col_offset in (-1, 0, 1):
            if row_offset == 0 and col_offset == 0:
                continue
            shifted = np.roll(
                active,
                shift=(-row_offset, -col_offset),
                axis=(0, 1),
            )
            if row_offset > 0:
                shifted[-row_offset:] = False
            elif row_offset < 0:
                shifted[:-row_offset] = False
            coast |= ~shifted
    return active & coast


def load_basin_attributes(root: Path) -> pd.DataFrame:
    paths = sorted(glob.glob(str(root / "*" / "hybas_*_lev12_v1c.shp")))
    if not paths:
        raise FileNotFoundError(f"no level-12 HydroBASINS shapefiles below {root}")
    frames = [
        gpd.read_file(
            path,
            columns=["HYBAS_ID", "NEXT_DOWN", "ENDO", "COAST"],
            ignore_geometry=True,
        )
        for path in paths
    ]
    records = pd.concat(frames, ignore_index=True).drop_duplicates("HYBAS_ID")
    return records.set_index("HYBAS_ID")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--topology", type=Path, required=True)
    parser.add_argument("--basin-candidate", type=Path, required=True)
    parser.add_argument("--hydrobasins-root", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    if args.output_dir.exists():
        raise FileExistsError(f"refusing to overwrite {args.output_dir}")
    args.output_dir.mkdir(parents=True)
    with netCDF4.Dataset(args.topology) as topo, netCDF4.Dataset(args.basin_candidate) as basin:
        lat = np.asarray(topo["lat"][:], dtype=float)
        lon = np.asarray(topo["lon"][:], dtype=float)
        ids = np.ma.filled(topo["downstream_id"][:], -1)
        downstream = np.ma.filled(topo["downstream"][:], -1)
        hybrid = np.ma.filled(topo["hybrid_status"][:], -1)
        reason = np.ma.filled(basin["topology_reason"][:], -1)
        basin_id = np.ma.filled(basin["source_basin_id"][:], 0)
        lake_id = np.ma.filled(basin["source_lake_id"][:], 0)
        acc = np.ma.filled(basin["anchor_accumulation_cells"][:], 0)
    active = ids > 0
    terminal = active & (ids == downstream)
    rows, cols = np.where(terminal)
    frame = pd.DataFrame({
        "routing_id": ids[rows, cols].astype(np.int64),
        "lat": lat[rows], "lon": lon[cols],
        "source_basin_id": basin_id[rows, cols].astype(np.uint64),
        "source_lake_id": lake_id[rows, cols].astype(np.uint32),
        "anchor_accumulation_30s_cells": acc[rows, cols].astype(np.int64),
        "hybrid_status": hybrid[rows, cols].astype(np.int8),
        "basin_topology_reason": reason[rows, cols].astype(np.int8),
        "coarse_active_mask_coast": coastal_mask(active)[rows, cols],
    })
    records = load_basin_attributes(args.hydrobasins_root)
    for column in ("NEXT_DOWN", "ENDO", "COAST"):
        frame[f"hydrobasins_{column.lower()}"] = frame["source_basin_id"].map(records[column])
    frame["terminal_class"] = "other_unresolved_terminal"
    endorheic = frame["hydrobasins_endo"].fillna(0).gt(0)
    hydro_coast = (
        frame["hydrobasins_coast"].fillna(0).gt(0)
        | frame["hydrobasins_next_down"].eq(0)
    ) & ~endorheic
    frame.loc[frame["basin_topology_reason"].eq(4) | (endorheic & frame["source_lake_id"].gt(0)), "terminal_class"] = "endorheic_lake_terminal"
    frame.loc[frame["basin_topology_reason"].eq(5) | (endorheic & frame["source_lake_id"].eq(0)), "terminal_class"] = "endorheic_land_terminal"
    frame.loc[hydro_coast | frame["basin_topology_reason"].eq(6), "terminal_class"] = "coastal_terminal"
    undecided = frame["terminal_class"].eq("other_unresolved_terminal")
    frame.loc[undecided & frame["basin_topology_reason"].eq(7), "terminal_class"] = "unresolved_external_lake_no_outlet"
    frame.loc[undecided & frame["basin_topology_reason"].eq(8), "terminal_class"] = "unresolved_no_legal_native_d8"
    frame.loc[undecided & (frame["basin_topology_reason"].eq(10) | frame["hybrid_status"].eq(2)), "terminal_class"] = "fallback_reverted_cycle_unresolved"
    undecided = frame["terminal_class"].eq("other_unresolved_terminal")
    frame.loc[undecided & frame["coarse_active_mask_coast"], "terminal_class"] = "coastal_mask_only_terminal"
    frame.to_csv(args.output_dir / "hybrid_terminal_cells.csv", index=False)
    unresolved_names = {
        "unresolved_external_lake_no_outlet", "unresolved_no_legal_native_d8",
        "fallback_reverted_cycle_unresolved", "other_unresolved_terminal",
    }
    unresolved = frame[frame["terminal_class"].isin(unresolved_names)].sort_values(
        "anchor_accumulation_30s_cells", ascending=False
    )
    unresolved.head(1000).to_csv(args.output_dir / "hybrid_unresolved_top1000_by_anchor_acc.csv", index=False)
    counts = frame["terminal_class"].value_counts().to_dict()
    summary = {
        "topology": str(args.topology), "terminal_cells": int(len(frame)),
        "classification_priority": "HydroBASINS ENDO, then COAST/NEXT_DOWN=0, then algorithmic unresolved reason",
        "class_counts": {name: int(counts.get(name, 0)) for name in CLASS_NAMES.values()},
        "unresolved_cells": int(len(unresolved)),
        "unresolved_anchor_acc_quantiles": {
            str(q): float(unresolved["anchor_accumulation_30s_cells"].quantile(q))
            for q in (0.5, 0.9, 0.95, 0.99, 1.0)
        },
        "unresolved_ge_anchor_acc": {
            str(v): int((unresolved["anchor_accumulation_30s_cells"] >= v).sum())
            for v in (100, 1000, 10000, 100000, 1000000)
        },
    }
    (args.output_dir / "hybrid_terminal_summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    fig = plt.figure(figsize=(16, 8))
    ax = plt.axes(projection=ccrs.Robinson())
    ax.set_global(); ax.coastlines(linewidth=0.45)
    for code, name in CLASS_NAMES.items():
        selected = frame["terminal_class"].eq(name).to_numpy()
        if selected.any():
            ax.scatter(lon[cols[selected]], lat[rows[selected]], s=1.5, color=COLORS[code],
                       label=f"{name} ({int(selected.sum()):,})", transform=ccrs.PlateCarree(),
                       rasterized=True)
    ax.legend(loc="lower left", fontsize=7, markerscale=4, framealpha=0.9)
    ax.set_title("Mainstem30s + center sink-fallback terminal classification")
    fig.savefig(args.output_dir / "hybrid_terminal_classification_global.png", dpi=220, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    main()
