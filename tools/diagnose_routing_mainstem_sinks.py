#!/usr/bin/env python3
"""Diagnose native sinks produced by maximum-ACC 30″ mainstem anchors."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

import netCDF4
import numpy as np
import rasterio
from rasterio.windows import Window

from vic_parameter.routing_upscale import trace_anchors_vectorized


def coastal_mask(active: np.ndarray) -> np.ndarray:
    adjacent_inactive = np.zeros(active.shape, dtype=bool)
    for drow in (-1, 0, 1):
        for dcol in (-1, 0, 1):
            if drow == dcol == 0:
                continue
            shifted = np.roll(active, dcol, axis=1)
            if drow > 0:
                shifted = np.vstack(
                    [np.zeros((drow, active.shape[1]), bool), shifted[:-drow]]
                )
            elif drow < 0:
                shifted = np.vstack(
                    [shifted[-drow:], np.zeros((-drow, active.shape[1]), bool)]
                )
            adjacent_inactive |= ~shifted
    return active & adjacent_inactive


def quantiles(values: np.ndarray) -> dict[str, float | int]:
    selected = values[np.isfinite(values)]
    return {
        "count": int(selected.size),
        "minimum": float(selected.min()),
        "median": float(np.median(selected)),
        "p95": float(np.percentile(selected, 95)),
        "maximum": float(selected.max()),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--strict", type=Path, required=True)
    parser.add_argument("--direction", type=Path, required=True)
    parser.add_argument("--accumulation", type=Path, required=True)
    parser.add_argument("--output-json", type=Path, required=True)
    parser.add_argument("--output-csv", type=Path, required=True)
    parser.add_argument("--block-rows", type=int, default=40)
    args = parser.parse_args()
    for output in (args.output_json, args.output_csv):
        if output.exists():
            raise FileExistsError(f"refusing to overwrite {output}")

    with netCDF4.Dataset(args.candidate) as candidate, netCDF4.Dataset(
        args.strict
    ) as strict:
        lat = np.asarray(candidate["lat"][:], dtype=np.float64)
        lon = np.asarray(candidate["lon"][:], dtype=np.float64)
        ids = np.ma.filled(candidate["downstream_id"][:], -1)
        downstream = np.ma.filled(candidate["downstream"][:], -1)
        strict_downstream = np.ma.filled(strict["downstream"][:], -1)
    active_south = ids > 0
    sink_south = active_south & (ids == downstream)
    strict_sink_south = active_south & (ids == strict_downstream)
    coast_south = coastal_mask(active_south)
    active = active_south[::-1]
    sink = sink_south[::-1]
    nrows, ncols = active.shape

    sink_rows, sink_cols = np.where(sink)
    alternative_rows = np.full(sink_rows.size, -1, dtype=np.int64)
    alternative_cols = np.full(sink_rows.size, -1, dtype=np.int64)
    selected_rows = np.full(sink_rows.size, -1, dtype=np.int64)
    selected_cols = np.full(sink_rows.size, -1, dtype=np.int64)
    selected_acc = np.full(sink_rows.size, np.nan)
    alternative_acc = np.full(sink_rows.size, np.nan)
    sink_lookup = np.full(active.shape, -1, dtype=np.int32)
    sink_lookup[sink_rows, sink_cols] = np.arange(sink_rows.size, dtype=np.int32)

    with rasterio.open(args.direction) as direction_source, rasterio.open(
        args.accumulation
    ) as accumulation_source:
        direction = direction_source.read(1)
        acc_nodata = int(accumulation_source.nodata)
        valid_codes = np.array([1, 2, 4, 8, 16, 32, 64, 128], dtype=np.uint8)
        for row0 in range(0, nrows, args.block_rows):
            row1 = min(nrows, row0 + args.block_rows)
            block_sink = sink[row0:row1]
            if not block_sink.any():
                continue
            fine_row0 = row0 * 10
            accumulation = accumulation_source.read(
                1, window=Window(0, fine_row0, direction_source.width, (row1-row0)*10)
            )
            acc_flat = accumulation.reshape(row1-row0, 10, ncols, 10).transpose(
                0, 2, 1, 3
            ).reshape(row1-row0, ncols, 100)
            dir_flat = direction[
                fine_row0:fine_row0 + (row1-row0)*10
            ].reshape(row1-row0, 10, ncols, 10).transpose(
                0, 2, 1, 3
            ).reshape(row1-row0, ncols, 100)
            local_rows, cols = np.where(block_sink)
            global_rows = row0 + local_rows
            sink_indices = sink_lookup[global_rows, cols]
            acc_values = acc_flat[local_rows, cols]
            dir_values = dir_flat[local_rows, cols]
            valid_acc = acc_values != acc_nodata
            comparable = np.where(valid_acc, acc_values, 0)
            chosen = np.argmax(comparable, axis=1)
            selected_rows[sink_indices] = global_rows * 10 + chosen // 10
            selected_cols[sink_indices] = cols * 10 + chosen % 10
            selected_acc[sink_indices] = acc_values[np.arange(chosen.size), chosen]
            if not np.all(dir_values[np.arange(chosen.size), chosen] == 0):
                raise ValueError("candidate native_sink anchor is not DIR=0")
            valid_nonzero = valid_acc & np.isin(dir_values, valid_codes)
            alternative_comparable = np.where(valid_nonzero, acc_values, 0)
            alternative = np.argmax(alternative_comparable, axis=1)
            has_alternative = valid_nonzero.any(axis=1)
            target_indices = sink_indices[has_alternative]
            alternative_rows[target_indices] = (
                global_rows[has_alternative] * 10
                + alternative[has_alternative] // 10
            )
            alternative_cols[target_indices] = (
                cols[has_alternative] * 10 + alternative[has_alternative] % 10
            )
            alternative_acc[target_indices] = alternative_comparable[
                has_alternative, alternative[has_alternative]
            ]

    has_alternative = alternative_rows >= 0
    native_nodata_chebyshev = np.full(sink_rows.size, 11, dtype=np.int8)
    for radius in range(0, 11):
        unresolved = native_nodata_chebyshev == 11
        if not unresolved.any():
            break
        for drow in range(-radius, radius + 1):
            for dcol in range(-radius, radius + 1):
                if max(abs(drow), abs(dcol)) != radius:
                    continue
                indices = np.flatnonzero(unresolved)
                rows_check = selected_rows[indices] + drow
                cols_check = selected_cols[indices] + dcol
                inside = (
                    (rows_check >= 0)
                    & (rows_check < direction.shape[0])
                    & (cols_check >= 0)
                    & (cols_check < direction.shape[1])
                )
                hit = np.zeros(indices.size, dtype=bool)
                hit[inside] = direction[rows_check[inside], cols_check[inside]] == 255
                native_nodata_chebyshev[indices[hit]] = radius
                unresolved = native_nodata_chebyshev == 11
    alt_target_rows = sink_rows.copy()
    alt_target_cols = sink_cols.copy()
    alt_status = np.full(sink_rows.size, 2, dtype=np.int8)
    alt_steps = np.zeros(sink_rows.size, dtype=np.int16)
    if has_alternative.any():
        traced = trace_anchors_vectorized(
            direction,
            alternative_rows[has_alternative],
            alternative_cols[has_alternative],
            factor_y=10,
            factor_x=10,
            nodata=255,
            max_steps=400,
        )
        alt_target_rows[has_alternative] = traced[0]
        alt_target_cols[has_alternative] = traced[1]
        alt_steps[has_alternative] = traced[2]
        alt_status[has_alternative] = traced[3]
    crossed = alt_status == 1
    crosses_active = np.zeros(sink_rows.size, dtype=bool)
    crosses_active[crossed] = active[alt_target_rows[crossed], alt_target_cols[crossed]]
    crosses_outside = crossed & ~crosses_active

    source_south_rows = nrows - 1 - sink_rows
    coastal = coast_south[source_south_rows, sink_cols]
    shared_strict = strict_sink_south[source_south_rows, sink_cols]
    ratio = alternative_acc / selected_acc
    classes = np.full(sink_rows.size, "no_valid_nonzero_direction", dtype=object)
    classes[has_alternative & (alt_status == 0)] = "alternative_ends_native_sink"
    classes[has_alternative & np.isin(alt_status, [2, 3, 4, 5, 6])] = (
        "alternative_other_terminal"
    )
    classes[crosses_outside] = "alternative_crosses_domain_outside"
    classes[crosses_active] = "alternative_crosses_active_cell"

    rows = []
    for index in range(sink_rows.size):
        rows.append(
            {
                "lat": lat[source_south_rows[index]],
                "lon": lon[sink_cols[index]],
                "coastal": int(coastal[index]),
                "also_strict_sink": int(shared_strict[index]),
                "native_nodata_within_1px": int(native_nodata_chebyshev[index] <= 1),
                "native_nodata_chebyshev_px_le10": (
                    int(native_nodata_chebyshev[index])
                    if native_nodata_chebyshev[index] <= 10
                    else -1
                ),
                "selected_sink_acc_cells": int(selected_acc[index]),
                "has_nonzero_direction_alternative": int(has_alternative[index]),
                "alternative_acc_cells": (
                    int(alternative_acc[index]) if has_alternative[index] else -1
                ),
                "alternative_to_sink_acc_ratio": (
                    float(ratio[index]) if has_alternative[index] else np.nan
                ),
                "alternative_trace_class": classes[index],
                "alternative_trace_steps": int(alt_steps[index]),
            }
        )
    args.output_csv.parent.mkdir(parents=True, exist_ok=True)
    with args.output_csv.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    regions = {
        "Amazon": (-82, -34, -21, 7),
        "Congo": (10, 34, -14, 6),
        "Nile": (22, 40, -5, 32),
        "Mississippi": (-115, -75, 25, 50),
        "Yangtze": (90, 123, 24, 36),
        "Ganges_Brahmaputra": (72, 98, 20, 32),
        "Indus": (64, 82, 22, 38),
        "Mekong": (94, 108, 8, 34),
    }
    region_counts = {}
    sink_lat = lat[source_south_rows]
    sink_lon = lon[sink_cols]
    for name, (west, east, south, north) in regions.items():
        inside = (
            (sink_lon >= west) & (sink_lon <= east)
            & (sink_lat >= south) & (sink_lat <= north)
        )
        region_counts[name] = {
            "native_sinks": int(inside.sum()),
            "noncoastal": int((inside & ~coastal).sum()),
            "alternative_crosses_active": int((inside & crosses_active).sum()),
        }
    report = {
        "native_sinks": int(sink_rows.size),
        "coastal": int(coastal.sum()),
        "noncoastal": int((~coastal).sum()),
        "also_strict_sink": int(shared_strict.sum()),
        "native_only_sink": int((~shared_strict).sum()),
        "native_nodata_proximity": {
            "within_1px": int((native_nodata_chebyshev <= 1).sum()),
            "within_5px": int((native_nodata_chebyshev <= 5).sum()),
            "within_10px": int((native_nodata_chebyshev <= 10).sum()),
            "farther_than_10px": int((native_nodata_chebyshev > 10).sum()),
            "noncoastal_within_10px": int(
                ((native_nodata_chebyshev <= 10) & ~coastal).sum()
            ),
        },
        "alternative_trace_class_counts": dict(Counter(classes.tolist())),
        "alternative_crosses_active_noncoastal": int(
            (crosses_active & ~coastal).sum()
        ),
        "alternative_crosses_active_coastal": int((crosses_active & coastal).sum()),
        "selected_sink_accumulation": quantiles(selected_acc),
        "alternative_to_sink_acc_ratio": quantiles(ratio[has_alternative]),
        "regions": region_counts,
        "interpretation": (
            "Diagnostic only. A nonzero-direction alternative is not automatically "
            "preferable to the maximum-ACC sink; it tests anchor sensitivity."
        ),
    }
    args.output_json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
