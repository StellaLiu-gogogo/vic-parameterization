#!/usr/bin/env python3
"""Merge independent evidence and map high-impact unresolved terminals."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cartopy.crs as ccrs
import geopandas as gpd
import matplotlib.pyplot as plt
import netCDF4
import numpy as np
import pandas as pd


def coordinate_key(frame: pd.DataFrame) -> pd.Series:
    return frame["lat"].round(6).astype(str) + "_" + frame["lon"].round(6).astype(str)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--terminals", type=Path, required=True)
    parser.add_argument("--native-sinks", type=Path, required=True)
    parser.add_argument("--hydrolakes", type=Path, required=True)
    parser.add_argument("--topology", type=Path, required=True)
    parser.add_argument("--minimum-acc", type=int, default=100_000)
    parser.add_argument("--accepted-endorheic-lake-id", type=int, action="append", default=[])
    parser.add_argument("--skip-atlas", action="store_true")
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    if args.output_dir.exists():
        raise FileExistsError(f"refusing to overwrite {args.output_dir}")
    args.output_dir.mkdir(parents=True)

    terminals = pd.read_csv(args.terminals)
    terminals = terminals[terminals["anchor_accumulation_30s_cells"] >= args.minimum_acc].copy()
    sinks = pd.read_csv(args.native_sinks)
    terminals["coordinate_key"] = coordinate_key(terminals)
    sinks["coordinate_key"] = coordinate_key(sinks)
    sink_columns = [
        "coordinate_key", "native_nodata_within_1px",
        "native_nodata_chebyshev_px_le10", "has_nonzero_direction_alternative",
        "alternative_acc_cells", "alternative_to_sink_acc_ratio",
        "alternative_trace_class", "alternative_trace_steps",
    ]
    evidence = terminals.merge(sinks[sink_columns], on="coordinate_key", how="left", validate="one_to_one")
    lake_ids = evidence.loc[evidence["source_lake_id"] > 0, "source_lake_id"].unique().tolist()
    lakes = gpd.read_file(
        args.hydrolakes,
        columns=["Hylak_id", "Lake_name", "Lake_type", "Lake_area", "Dis_avg", "Wshd_area", "Pour_long", "Pour_lat"],
        ignore_geometry=True,
    )
    lakes = lakes[lakes["Hylak_id"].isin(lake_ids)].set_index("Hylak_id")
    for column in lakes.columns:
        evidence[f"hydrolakes_{column.lower()}"] = evidence["source_lake_id"].map(lakes[column])

    accepted = set(args.accepted_endorheic_lake_id)
    evidence["scientific_screen"] = "interior_terminal_requires_review"
    native_water_edge = evidence["native_nodata_chebyshev_px_le10"].ge(0)
    evidence.loc[native_water_edge & evidence["source_lake_id"].eq(0), "scientific_screen"] = "native_coast_supported_terminal"
    evidence.loc[evidence["source_lake_id"].isin(accepted), "scientific_screen"] = "accepted_endorheic_lake_terminal"
    evidence.loc[evidence["source_lake_id"].gt(0) & ~evidence["source_lake_id"].isin(accepted), "scientific_screen"] = "external_lake_requires_outlet_review"
    evidence = evidence.sort_values("anchor_accumulation_30s_cells", ascending=False)
    evidence.to_csv(args.output_dir / "high_impact_terminal_evidence.csv", index=False)

    if not args.skip_atlas:
        with netCDF4.Dataset(args.topology) as source:
            lat = np.asarray(source["lat"][:], dtype=float)
            lon = np.asarray(source["lon"][:], dtype=float)
            ids = np.ma.filled(source["downstream_id"][:], -1)
            downstream = np.ma.filled(source["downstream"][:], -1)
        id_to_position = {int(value): index for index, value in enumerate(ids.ravel()) if value > 0}
        ncols = 4
        nrows = int(np.ceil(len(evidence) / ncols))
        fig, axes = plt.subplots(
            nrows, ncols, figsize=(16, 3.7 * nrows),
            subplot_kw={"projection": ccrs.PlateCarree()}, squeeze=False,
        )
        for axis, (_, record) in zip(axes.ravel(), evidence.iterrows()):
            center_lat, center_lon = float(record["lat"]), float(record["lon"])
            axis.set_extent([center_lon - 2, center_lon + 2, center_lat - 2, center_lat + 2])
            axis.coastlines(resolution="110m", linewidth=0.8)
            row_mask = np.abs(lat - center_lat) <= 2
            col_mask = np.abs(((lon - center_lon + 180) % 360) - 180) <= 2
            rr, cc = np.where((ids > 0) & row_mask[:, None] & col_mask[None, :])
            for row, col in zip(rr, cc):
                source_id = int(ids[row, col]); target_id = int(downstream[row, col])
                if source_id == target_id or target_id not in id_to_position:
                    continue
                target_flat = id_to_position[target_id]
                target_row, target_col = np.unravel_index(target_flat, ids.shape)
                delta_lon = ((lon[target_col] - lon[col] + 180) % 360) - 180
                if abs(delta_lon) > 1 or abs(lat[target_row] - lat[row]) > 1:
                    continue
                axis.plot(
                    [lon[col], lon[col] + delta_lon], [lat[row], lat[target_row]],
                    color="#2166ac", alpha=0.12, linewidth=0.35, transform=ccrs.PlateCarree(),
                )
            color = {
                "native_coast_supported_terminal": "#238b45",
                "accepted_endorheic_lake_terminal": "#756bb1",
                "external_lake_requires_outlet_review": "#d7301f",
                "interior_terminal_requires_review": "#000000",
            }[record["scientific_screen"]]
            axis.scatter([center_lon], [center_lat], marker="*", s=95, color=color, edgecolor="white", linewidth=0.6, zorder=5)
            lake_name = record.get("hydrolakes_lake_name")
            lake_text = f"; {lake_name}" if pd.notna(lake_name) else ""
            axis.set_title(
                f"ID {int(record['routing_id'])}; ACC={int(record['anchor_accumulation_30s_cells']):,}\n"
                f"{record['scientific_screen']}{lake_text}", fontsize=8,
            )
        for axis in axes.ravel()[len(evidence):]:
            axis.set_visible(False)
        fig.suptitle("High-impact unresolved terminals: local hybrid topology and independent terminal evidence", fontsize=13)
        fig.tight_layout()
        fig.savefig(args.output_dir / "high_impact_terminal_local_topology_atlas.png", dpi=220, bbox_inches="tight")
        plt.close(fig)

    counts = evidence["scientific_screen"].value_counts().to_dict()
    summary = {
        "minimum_anchor_accumulation_30s_cells": args.minimum_acc,
        "terminals_evaluated": int(len(evidence)),
        "accepted_endorheic_lake_ids": sorted(accepted),
        "screen_counts": {key: int(value) for key, value in counts.items()},
        "note": "Scientific screen is evidence triage, not an instruction to alter topology.",
    }
    (args.output_dir / "high_impact_terminal_summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
