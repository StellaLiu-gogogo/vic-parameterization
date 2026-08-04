#!/usr/bin/env python3
"""Build a topology-only 5′ candidate from constrained native 30″ D8 paths."""

from __future__ import annotations

import argparse
import json
import os
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import netCDF4
import numpy as np
import rasterio
import shapefile
from rasterio.windows import Window

from vic_parameter.basin_topology import (
    choose_topology_candidate,
    directed_cycles,
    external_lake_unresolved_mask,
    legal_topology_candidate_mask,
    nonself_cycle_nodes,
    repair_topology_cycles,
)
from vic_parameter.routing_basins import BasinRecord
from vic_parameter.routing_constraint_archive import (
    BASIN_REGIONS,
    validate_next_down_acyclic,
    write_json_new,
)
from vic_parameter.routing_upscale import ESRI_D8_OFFSETS, trace_anchors_vectorized


REASONS = {
    "inactive": 0,
    "basin_native_d8": 1,
    "lake_internal_native_d8": 2,
    "lake_external_outlet_native_d8": 3,
    "endorheic_lake_terminal": 4,
    "endorheic_land_terminal": 5,
    "coastal_terminal": 6,
    "unresolved_external_lake_no_outlet": 7,
    "unresolved_no_legal_native_d8": 8,
    "no_valid_accumulation": 9,
    "unresolved_cycle_no_acyclic_native_d8": 10,
}

REPAIR_REASONS = {
    "not_repaired": 0,
    "cycle_repaired_with_legal_native_d8": 1,
    "unresolved_cycle_no_acyclic_native_d8": 2,
}


def load_basins(extracted: Path) -> dict[int, BasinRecord]:
    records = {}
    for region in BASIN_REGIONS:
        shape = (
            extracted
            / "hydrobasins"
            / region
            / f"hybas_{region}_lev12_v1c.shp"
        )
        with shapefile.Reader(str(shape)) as reader:
            for row in reader.iterRecords(
                fields=["HYBAS_ID", "NEXT_DOWN", "ENDO", "COAST"]
            ):
                basin_id, next_down, endo, coast = map(int, row)
                records[basin_id] = BasinRecord(
                    basin_id, next_down, endo > 0, coast > 0
                )
    validate_next_down_acyclic(
        records.keys(), (record.next_down for record in records.values())
    )
    return records


def _reshape_fine(values: np.ndarray, block_rows: int, ncols: int) -> np.ndarray:
    return (
        values.reshape(block_rows, 10, ncols, 10)
        .transpose(0, 2, 1, 3)
        .reshape(block_rows * ncols, 100)
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--direction", type=Path, required=True)
    parser.add_argument("--accumulation", type=Path, required=True)
    parser.add_argument("--basin-raster", type=Path, required=True)
    parser.add_argument("--lake-raster", type=Path, required=True)
    parser.add_argument("--constraint-manifest", type=Path, required=True)
    parser.add_argument("--extracted", type=Path, required=True)
    parser.add_argument("--strict-routing", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--coarse-block-rows", type=int, default=4)
    parser.add_argument("--max-steps", type=int, default=400)
    args = parser.parse_args()
    if args.output.exists() or args.report.exists():
        raise FileExistsError("refusing to overwrite topology output/report")
    manifest = json.loads(args.constraint_manifest.read_text(encoding="utf-8"))
    lake_semantics = manifest.get("lake_rasterization_semantics")
    if lake_semantics not in {"center", "all_touched"}:
        raise ValueError(
            "topology requires explicit center or all_touched lake semantics"
        )
    resolution = manifest.get("basin_overlap_resolution", {})
    if resolution.get("policy") != "mask_ambiguous":
        raise ValueError("topology requires explicit mask_ambiguous basin policy")

    basins = load_basins(args.extracted)
    with netCDF4.Dataset(args.strict_routing) as strict:
        lat = np.asarray(strict["lat"][:], dtype=np.float64)
        lon = np.asarray(strict["lon"][:], dtype=np.float64)
        ids_south = np.ma.filled(strict["downstream_id"][:], -1).astype(np.int32)
    ids_north = ids_south[::-1]
    active = ids_north > 0
    nrows, ncols = active.shape
    downstream = ids_north.copy()
    reason = np.full(active.shape, REASONS["inactive"], dtype=np.int8)
    source_basin_out = np.zeros(active.shape, dtype=np.uint64)
    source_lake_out = np.zeros(active.shape, dtype=np.uint32)
    anchor_acc = np.zeros(active.shape, dtype=np.uint32)
    # First-crossing native D8 can only enter one of eight adjacent 5′ cells.
    candidate_targets = np.full((*active.shape, 8), -1, dtype=np.int32)
    candidate_scores = np.zeros((*active.shape, 8), dtype=np.uint32)
    candidate_reasons = np.zeros((*active.shape, 8), dtype=np.int8)

    with rasterio.open(args.direction) as direction_source, rasterio.open(
        args.accumulation
    ) as accumulation_source, rasterio.open(args.basin_raster) as basin_source, rasterio.open(
        args.lake_raster
    ) as lake_source:
        expected = (nrows * 10, ncols * 10)
        sources = (direction_source, accumulation_source, basin_source, lake_source)
        if any(source.shape != expected for source in sources):
            raise ValueError("30s inputs do not align 10x10 with strict routing")
        if len({source.transform for source in sources}) != 1:
            raise ValueError("30s input transforms differ")
        direction = direction_source.read(1)
        basin_grid = basin_source.read(1)
        lake_grid = lake_source.read(1)
        acc_nodata = accumulation_source.nodata
        valid_d8 = np.array(list(ESRI_D8_OFFSETS), dtype=np.uint8)
        for row0 in range(0, nrows, args.coarse_block_rows):
            row1 = min(nrows, row0 + args.coarse_block_rows)
            block_rows = row1 - row0
            fine_row0 = row0 * 10
            fine_height = block_rows * 10
            window = Window(0, fine_row0, direction_source.width, fine_height)
            acc = _reshape_fine(
                accumulation_source.read(1, window=window), block_rows, ncols
            )
            flow = _reshape_fine(
                direction[fine_row0 : fine_row0 + fine_height], block_rows, ncols
            )
            source_basin = _reshape_fine(
                basin_grid[fine_row0 : fine_row0 + fine_height], block_rows, ncols
            )
            source_lake = _reshape_fine(
                lake_grid[fine_row0 : fine_row0 + fine_height], block_rows, ncols
            )
            ncells = block_rows * ncols
            valid_acc = acc != acc_nodata
            comparable = np.where(valid_acc, acc, 0)
            primary = np.argmax(comparable, axis=1)
            has_acc = valid_acc.any(axis=1)

            coarse_rows = np.repeat(np.arange(row0, row1), ncols)
            coarse_cols = np.tile(np.arange(ncols), block_rows)
            fine_rows = (
                coarse_rows[:, None] * 10
                + np.repeat(np.arange(10), 10)[None, :]
            )
            fine_cols = (
                coarse_cols[:, None] * 10
                + np.tile(np.arange(10), 10)[None, :]
            )
            traceable = valid_acc & np.isin(flow, valid_d8)
            flat_traceable = traceable.ravel()
            target_rows = np.repeat(coarse_rows, 100)
            target_cols = np.repeat(coarse_cols, 100)
            trace_status = np.zeros(ncells * 100, dtype=np.int8)
            exit_rows = fine_rows.ravel().copy()
            exit_cols = fine_cols.ravel().copy()
            if flat_traceable.any():
                traced = trace_anchors_vectorized(
                    direction,
                    fine_rows.ravel()[flat_traceable],
                    fine_cols.ravel()[flat_traceable],
                    factor_y=10,
                    factor_x=10,
                    nodata=int(direction_source.nodata),
                    max_steps=args.max_steps,
                    return_exit=True,
                )
                target_rows[flat_traceable] = traced[0]
                target_cols[flat_traceable] = traced[1]
                trace_status[flat_traceable] = traced[3]
                exit_rows[flat_traceable] = traced[4]
                exit_cols[flat_traceable] = traced[5]
            crossed_active = np.zeros(ncells * 100, dtype=bool)
            crossed = trace_status == 1
            crossed_active[crossed] = active[
                target_rows[crossed], target_cols[crossed]
            ]
            target_basin = source_basin.ravel().copy()
            target_lake = source_lake.ravel().copy()
            target_basin[crossed] = basin_grid[
                exit_rows[crossed], exit_cols[crossed]
            ]
            target_lake[crossed] = lake_grid[
                exit_rows[crossed], exit_cols[crossed]
            ]

            for local in np.flatnonzero(active[row0:row1].ravel()):
                row = row0 + local // ncols
                col = local % ncols
                if not has_acc[local]:
                    reason[row, col] = REASONS["no_valid_accumulation"]
                    continue
                start = local * 100
                stop = start + 100
                primary_index = int(primary[local])
                source_basin_out[row, col] = source_basin[local, primary_index]
                source_lake_out[row, col] = source_lake[local, primary_index]
                anchor_acc[row, col] = comparable[local, primary_index]
                choice = choose_topology_candidate(
                    acc[local],
                    source_basin[local],
                    target_basin[start:stop],
                    source_lake[local],
                    target_lake[start:stop],
                    crossed_active[start:stop],
                    trace_status[start:stop],
                    primary_index,
                    basins,
                )
                legal, primary_lake, _ = legal_topology_candidate_mask(
                    acc[local],
                    source_basin[local],
                    target_basin[start:stop],
                    source_lake[local],
                    crossed_active[start:stop],
                    trace_status[start:stop],
                    primary_index,
                    basins,
                )
                unique_targets: dict[int, tuple[int, int]] = {}
                for offset in np.flatnonzero(legal):
                    target_id = int(
                        ids_north[
                            target_rows[start + offset],
                            target_cols[start + offset],
                        ]
                    )
                    score = int(acc[local, offset])
                    semantic_reason = (
                        REASONS["basin_native_d8"]
                        if primary_lake == 0
                        else REASONS[
                            "lake_internal_native_d8"
                            if int(target_lake[start + offset]) == primary_lake
                            else "lake_external_outlet_native_d8"
                        ]
                    )
                    previous = unique_targets.get(target_id)
                    if previous is None or score > previous[0]:
                        unique_targets[target_id] = (score, semantic_reason)
                ranked = sorted(
                    unique_targets.items(),
                    key=lambda item: (-item[1][0], item[0]),
                )
                if len(ranked) > 8:
                    raise AssertionError("native first crossings exceed 8 neighbours")
                for slot, (target_id, (score, semantic_reason)) in enumerate(ranked):
                    candidate_targets[row, col, slot] = target_id
                    candidate_scores[row, col, slot] = score
                    candidate_reasons[row, col, slot] = semantic_reason
                reason[row, col] = REASONS[choice.reason]
                if choice.candidate_index is not None:
                    index = start + choice.candidate_index
                    downstream[row, col] = ids_north[
                        target_rows[index], target_cols[index]
                    ]

    active_endo = np.fromiter(
        (
            bool(
                basins.get(int(basin_id))
                and basins[int(basin_id)].endorheic
            )
            for basin_id in source_basin_out[active]
        ),
        dtype=bool,
        count=int(active.sum()),
    )
    endo_grid = np.zeros(active.shape, dtype=bool)
    endo_grid[active] = active_endo
    lake_unresolved_active = external_lake_unresolved_mask(
        ids_north[active],
        downstream[active],
        source_lake_out[active],
        endo_grid[active],
    )
    lake_unresolved = np.zeros(active.shape, dtype=bool)
    lake_unresolved[active] = lake_unresolved_active
    downstream[lake_unresolved] = ids_north[lake_unresolved]
    reason[lake_unresolved] = REASONS["unresolved_external_lake_no_outlet"]
    candidate_targets[lake_unresolved] = -1

    active_ids = ids_north[active]
    initial_downstream = downstream[active].copy()
    initial_cycles = directed_cycles(active_ids, initial_downstream)
    initial_cycle_positions = (
        np.concatenate(initial_cycles)
        if initial_cycles
        else np.empty(0, dtype=np.int64)
    )
    initial_cycle_lengths = Counter(int(cycle.size) for cycle in initial_cycles)
    active_basins = source_basin_out[active]
    active_lakes = source_lake_out[active]
    repair = repair_topology_cycles(
        active_ids,
        initial_downstream,
        candidate_targets[active],
        candidate_scores[active],
    )
    downstream[active] = repair.downstream
    repair_grid = np.zeros(active.shape, dtype=np.int8)
    repair_grid[active] = repair.repair_code
    active_reason = reason[active]
    selected = repair.selected_candidate
    repaired_positions = np.flatnonzero(selected >= 0)
    active_candidates = candidate_reasons[active]
    active_reason[repaired_positions] = active_candidates[
        repaired_positions, selected[repaired_positions]
    ]
    active_reason[repair.repair_code == 2] = REASONS[
        "unresolved_cycle_no_acyclic_native_d8"
    ]
    reason[active] = active_reason
    post_repair_lake_unresolved = external_lake_unresolved_mask(
        active_ids,
        downstream[active],
        source_lake_out[active],
        endo_grid[active],
    )
    newly_unresolved_lakes = (
        post_repair_lake_unresolved & ~lake_unresolved_active
    )
    if newly_unresolved_lakes.any():
        # Never invent an outlet after cycle repair.  Keep these cells as
        # explicit unresolved terminals so the candidate remains acyclic but
        # cannot be mistaken for a scientifically accepted lake topology.
        active_downstream = downstream[active]
        active_downstream[newly_unresolved_lakes] = active_ids[
            newly_unresolved_lakes
        ]
        downstream[active] = active_downstream
        active_reason = reason[active]
        active_reason[newly_unresolved_lakes] = REASONS[
            "unresolved_external_lake_no_outlet"
        ]
        reason[active] = active_reason

    counts = Counter()
    reverse_reason = {value: key for key, value in REASONS.items()}
    for code, count in zip(*np.unique(reason[active], return_counts=True)):
        counts[reverse_reason[int(code)]] = int(count)
    valid_ids = set(ids_north[active].tolist())
    missing = int(
        sum(int(value) not in valid_ids for value in downstream[active])
    )
    cycle_ids = nonself_cycle_nodes(ids_north[active], downstream[active])
    temporary = args.output.with_name(f".{args.output.name}.tmp-{os.getpid()}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with netCDF4.Dataset(temporary, "w", format="NETCDF4") as output:
        output.createDimension("lat", nrows)
        output.createDimension("lon", ncols)
        output.createVariable("lat", "f8", ("lat",))[:] = lat
        output.createVariable("lon", "f8", ("lon",))[:] = lon
        kwargs = {"zlib": True, "complevel": 4, "shuffle": True}
        output.createVariable("downstream_id", "i4", ("lat", "lon"), fill_value=-1, **kwargs)[:] = ids_south
        output.createVariable("downstream", "i4", ("lat", "lon"), fill_value=-1, **kwargs)[:] = np.where(active, downstream, -1)[::-1]
        status = output.createVariable("topology_reason", "i1", ("lat", "lon"), fill_value=-1, **kwargs)
        status[:] = np.where(active, reason, -1)[::-1]
        status.flag_values = np.array(list(REASONS.values()), dtype=np.int8)
        status.flag_meanings = " ".join(REASONS)
        repair_status = output.createVariable(
            "topology_cycle_repair", "i1", ("lat", "lon"), fill_value=-1, **kwargs
        )
        repair_status[:] = np.where(active, repair_grid, -1)[::-1]
        repair_status.flag_values = np.array(
            list(REPAIR_REASONS.values()), dtype=np.int8
        )
        repair_status.flag_meanings = " ".join(REPAIR_REASONS)
        output.createVariable("source_basin_id", "u8", ("lat", "lon"), fill_value=0, **kwargs)[:] = source_basin_out[::-1]
        output.createVariable("source_lake_id", "u4", ("lat", "lon"), fill_value=0, **kwargs)[:] = source_lake_out[::-1]
        output.createVariable("anchor_accumulation_cells", "u4", ("lat", "lon"), fill_value=0, **kwargs)[:] = anchor_acc[::-1]
        output.product_scope = "topology-only candidate; no UH, slope, distance, tp, or propagation parameters"
        output.constraint_manifest = str(args.constraint_manifest)
        output.lake_rasterization_semantics = lake_semantics
    temporary.rename(args.output)
    report = {
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "output": str(args.output),
        "scope": "topology_only",
        "lake_rasterization_semantics": lake_semantics,
        "constraint_manifest": str(args.constraint_manifest),
        "active_cells": int(active.sum()),
        "reason_counts": dict(counts),
        "downstream_id_not_found": missing,
        "explicit_self_links": int((active & (downstream == ids_north)).sum()),
        "nonself_cycle_nodes": len(cycle_ids),
        "nonself_cycle_id_sample": cycle_ids[:100],
        "initial_nonself_cycles": len(initial_cycles),
        "initial_nonself_cycle_nodes": int(initial_cycle_positions.size),
        "initial_cycle_length_counts": {
            str(length): count
            for length, count in sorted(initial_cycle_lengths.items())
        },
        "initial_cycle_maximum_length": int(
            max(initial_cycle_lengths, default=0)
        ),
        "initial_cycle_lake_nodes": int(
            (active_lakes[initial_cycle_positions] > 0).sum()
        ),
        "initial_cycles_spanning_multiple_basins": int(
            sum(
                np.unique(active_basins[cycle]).size > 1
                for cycle in initial_cycles
            )
        ),
        "cycle_repaired_with_legal_native_d8": repair.repaired_cycles,
        "unresolved_cycles_without_acyclic_native_d8": repair.unresolved_cycles,
        "external_lake_cells_unresolved_after_cycle_repair": int(
            newly_unresolved_lakes.sum()
        ),
        "unresolved_cells": int(
            np.isin(
                reason,
                [
                    REASONS["unresolved_external_lake_no_outlet"],
                    REASONS["unresolved_no_legal_native_d8"],
                    REASONS["no_valid_accumulation"],
                    REASONS["unresolved_cycle_no_acyclic_native_d8"],
                ],
            )[active].sum()
        ),
    }
    write_json_new(args.report, report)


if __name__ == "__main__":
    main()
