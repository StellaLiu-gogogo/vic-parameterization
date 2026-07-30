#!/usr/bin/env python3
"""Audit center-rasterized HydroLAKES against strict VIC-WUR routing."""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import netCDF4
import numpy as np
import rasterio
import shapefile
from rasterio.windows import Window

from vic_parameter.lake_routing_audit import PAIR_DTYPE, audit_lake_pairs, unique_pairs
from vic_parameter.routing_constraint_archive import BASIN_REGIONS, write_json_new

BASIN_PAIR_DTYPE = np.dtype([("lake", "<u4"), ("basin", "<u8")])


def read_endo_ids(extracted: Path) -> set[int]:
    result = set()
    for region in BASIN_REGIONS:
        shape = (
            extracted
            / "hydrobasins"
            / region
            / f"hybas_{region}_lev12_v1c.shp"
        )
        with shapefile.Reader(str(shape)) as reader:
            for record in reader.iterRecords(fields=["HYBAS_ID", "ENDO"]):
                if int(record[1]) > 0:
                    result.add(int(record[0]))
    return result


def collect_pairs(lake_path: Path, basin_path: Path, coarse_shape) -> tuple[np.ndarray, np.ndarray]:
    """Collect unique lake-cell and lake-basin pairs in 100-row stripes."""
    nrows, ncols = coarse_shape
    cell_chunks = []
    basin_chunks = []
    with rasterio.open(lake_path) as lakes, rasterio.open(basin_path) as basins:
        if lakes.shape != (nrows * 10, ncols * 10) or basins.shape != lakes.shape:
            raise ValueError("constraint raster does not align 10x10 with routing")
        for row0 in range(0, lakes.height, 100):
            height = min(100, lakes.height - row0)
            window = Window(0, row0, lakes.width, height)
            lake = lakes.read(1, window=window)
            basin = basins.read(1, window=window)
            coarse_rows = (np.arange(row0, row0 + height) // 10)[:, None]
            coarse_cols = np.arange(lakes.width)[None, :] // 10
            cells = coarse_rows * ncols + coarse_cols
            cell_chunks.append(unique_pairs(lake, np.broadcast_to(cells, lake.shape)))
            valid = lake > 0
            pair = np.empty(int(valid.sum()), dtype=BASIN_PAIR_DTYPE)
            pair["lake"] = lake[valid]
            pair["basin"] = basin[valid].astype(np.uint64)
            pair = np.unique(pair[pair["basin"] > 0])
            basin_chunks.append(pair)
    return np.unique(np.concatenate(cell_chunks)), np.unique(np.concatenate(basin_chunks))


def write_csv_new(path: Path, rows: list[dict]) -> None:
    if path.exists():
        raise FileExistsError(f"refusing to overwrite {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--lake-raster", type=Path, required=True)
    parser.add_argument("--basin-raster", type=Path, required=True)
    parser.add_argument("--raster-manifest", type=Path, required=True)
    parser.add_argument("--extracted", type=Path, required=True)
    parser.add_argument("--routing", type=Path, required=True)
    parser.add_argument("--output-json", type=Path, required=True)
    parser.add_argument("--output-csv", type=Path, required=True)
    args = parser.parse_args()
    raster_manifest = json.loads(args.raster_manifest.read_text(encoding="utf-8"))
    if raster_manifest.get("lake_rasterization_semantics") != "center":
        raise ValueError(
            "audit requires a manifest declaring center lake semantics"
        )

    with netCDF4.Dataset(args.routing) as routing:
        lat = np.asarray(routing["lat"][:])
        lon = np.asarray(routing["lon"][:])
        ids_south = np.ma.filled(routing["downstream_id"][:], -1)
        downstream_south = np.ma.filled(routing["downstream"][:], -1)
    active_north = ids_south[::-1] > 0
    ids_north = ids_south[::-1]
    downstream_north = downstream_south[::-1]
    cell_pairs, basin_pairs = collect_pairs(
        args.lake_raster, args.basin_raster, ids_south.shape
    )
    classified, summary = audit_lake_pairs(
        cell_pairs, active_north, ids_north, downstream_north
    )
    endo_ids = read_endo_ids(args.extracted)
    lake_basins: dict[int, set[int]] = defaultdict(set)
    for pair in basin_pairs:
        lake_basins[int(pair["lake"])].add(int(pair["basin"]))

    rows = []
    for lake_id in np.unique(classified["lake"]):
        selected = classified[classified["lake"] == lake_id]
        basins = lake_basins[int(lake_id)]
        endo = {basin in endo_ids for basin in basins}
        rows.append(
            {
                "lake_id": int(lake_id),
                "active_vic_cells": int(selected.size),
                "self_link_cells": int(selected["self_link"].sum()),
                "internal_link_cells": int(selected["internal_link"].sum()),
                "external_outlet_cells": int(selected["external_outlet"].sum()),
                "missing_downstream_cells": int(
                    selected["missing_downstream"].sum()
                ),
                "has_external_outlet": int(selected["external_outlet"].any()),
                "hydrobasins_count": len(basins),
                "endo_any": int(True in endo),
                "endo_all": int(bool(endo) and endo == {True}),
                "endo_mixed": int(endo == {False, True}),
            }
        )
    write_csv_new(args.output_csv, rows)
    report = {
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "routing": str(args.routing),
        "lake_raster": str(args.lake_raster),
        "raster_manifest": str(args.raster_manifest),
        "lake_semantics": "center",
        "strict_contract": {
            "shape": list(ids_south.shape),
            "lat_order": "south_to_north",
            "active_cells": int((ids_south > 0).sum()),
            "explicit_self_links": int(
                ((ids_south > 0) & (ids_south == downstream_south)).sum()
            ),
        },
        "pair_summary": summary,
        "lakes_with_active_vic_cells": len(rows),
        "lakes_with_external_outlet": sum(row["has_external_outlet"] for row in rows),
        "lakes_without_external_outlet": sum(
            not row["has_external_outlet"] for row in rows
        ),
        "lakes_endo_any": sum(row["endo_any"] for row in rows),
        "lakes_endo_all": sum(row["endo_all"] for row in rows),
        "lakes_endo_mixed": sum(row["endo_mixed"] for row in rows),
        "per_lake_csv": str(args.output_csv),
    }
    write_json_new(args.output_json, report)


if __name__ == "__main__":
    main()
