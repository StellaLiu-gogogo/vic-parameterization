#!/usr/bin/env python3
"""Audit global breached DEM and Whitebox D8 candidates on the VIC domain."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

import netCDF4
import numpy as np
import rasterio


D8_OFFSETS = {
    # GeoTIFF row indices increase southward. Whitebox codes remain geographic
    # directions, so north has a negative row offset.
    1: (-1, 1),
    2: (0, 1),
    4: (1, 1),
    8: (1, 0),
    16: (1, -1),
    32: (0, -1),
    64: (-1, -1),
    128: (-1, 0),
}
VALID_D8 = np.array([0, *D8_OFFSETS], dtype=np.int16)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--domain", type=Path, required=True)
    parser.add_argument("--original-dem", type=Path, required=True)
    parser.add_argument("--baseline-dem", type=Path, required=True)
    parser.add_argument("--baseline-flow", type=Path, required=True)
    parser.add_argument("--reference-routing", type=Path)
    parser.add_argument(
        "--candidate", action="append", nargs=3, metavar=("NAME", "DEM", "FLOW")
    )
    parser.add_argument("--output", type=Path, required=True)
    return parser.parse_args()


def read_raster(path: Path) -> tuple[np.ma.MaskedArray, rasterio.Affine]:
    with rasterio.open(path) as src:
        return src.read(1, masked=True), src.transform


def read_domain(path: Path, raster_transform: rasterio.Affine) -> np.ndarray:
    with netCDF4.Dataset(path) as ds:
        mask = np.ma.filled(ds["mask"][:], 0) == 1
        lat = np.asarray(ds["lat"][:], dtype=np.float64)
    raster_lat_descending = raster_transform.e < 0
    domain_lat_descending = lat[0] > lat[-1]
    if raster_lat_descending != domain_lat_descending:
        mask = mask[::-1]
    return mask


def cycle_lengths(next_flat: np.ndarray) -> list[int]:
    indegree = np.bincount(next_flat, minlength=next_flat.size)
    queue = np.flatnonzero(indegree == 0).tolist()
    head = 0
    while head < len(queue):
        node = queue[head]
        head += 1
        target = int(next_flat[node])
        indegree[target] -= 1
        if indegree[target] == 0:
            queue.append(target)
    remaining = np.flatnonzero(indegree > 0)
    seen: set[int] = set()
    lengths: list[int] = []
    for start in remaining:
        node = int(start)
        if node in seen:
            continue
        length = 0
        while node not in seen:
            seen.add(node)
            length += 1
            node = int(next_flat[node])
        lengths.append(length)
    return lengths


def coastal_mask(active: np.ndarray) -> np.ndarray:
    coast = np.zeros_like(active)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if dy == dx == 0:
                continue
            shifted = np.roll(active, (dy, dx), axis=(0, 1))
            if dy > 0:
                shifted[:dy] = False
            elif dy < 0:
                shifted[dy:] = False
            coast |= ~shifted
    return active & coast


def build_topology(
    flow: np.ndarray,
    active: np.ndarray,
    reference_downstream: np.ndarray | None = None,
) -> dict[str, object]:
    nrows, ncols = active.shape
    rows, cols = np.where(active)
    flat_ids = rows * ncols + cols
    active_lookup = np.full(active.size, -1, dtype=np.int64)
    active_lookup[flat_ids] = np.arange(flat_ids.size)
    target_rows = rows.copy()
    target_cols = cols.copy()
    values = flow[rows, cols]
    for code, (dy, dx) in D8_OFFSETS.items():
        selected = values == code
        target_rows[selected] += dy
        target_cols[selected] += dx
    in_bounds = (
        (target_rows >= 0)
        & (target_rows < nrows)
        & (target_cols >= 0)
        & (target_cols < ncols)
    )
    target_active = np.zeros(rows.size, dtype=bool)
    target_active[in_bounds] = active[
        target_rows[in_bounds], target_cols[in_bounds]
    ]
    forced = (values != 0) & (~in_bounds | ~target_active)
    target_rows[forced] = rows[forced]
    target_cols[forced] = cols[forced]
    target_flat = target_rows * ncols + target_cols
    next_active = active_lookup[target_flat]
    if np.any(next_active < 0):
        raise ValueError("topology contains a downstream target outside active domain")
    cycles = cycle_lengths(next_active)
    outlet = target_flat == flat_ids
    outlet_grid = np.zeros(active.shape, dtype=bool)
    outlet_grid[rows[outlet], cols[outlet]] = True
    coast = coastal_mask(active)
    result = {
        "outlets": int(outlet.sum()),
        "coastal_outlets": int(np.count_nonzero(outlet_grid & coast)),
        "noncoastal_outlets": int(np.count_nonzero(outlet_grid & ~coast)),
        "forced_outlets_from_domain_boundary": int(forced.sum()),
        "date_line_edge_outlets": int(
            outlet_grid[:, 0].sum() + outlet_grid[:, -1].sum()
        ),
        "cycles_total": len(cycles),
        "self_cycles": int(sum(length == 1 for length in cycles)),
        "multi_cell_cycles": int(sum(length > 1 for length in cycles)),
        "maximum_cycle_length": int(max(cycles, default=0)),
        "cycle_length_counts": {
            str(length): int(count)
            for length, count in sorted(Counter(cycles).items())
        },
    }
    if reference_downstream is not None:
        # Routing ids use the NetCDF grid with latitude increasing south-to-north,
        # whereas the GeoTIFF rows run north-to-south.
        target_netcdf_rows = nrows - 1 - target_rows
        candidate_downstream = target_netcdf_rows * ncols + target_cols + 1
        reference_values = reference_downstream[rows, cols]
        agreement = candidate_downstream == reference_values
        result["reference_identical_downstream_links"] = int(agreement.sum())
        result["reference_different_downstream_links"] = int((~agreement).sum())
        result["reference_link_agreement_fraction"] = float(agreement.mean())
    return result


def delta_summary(
    candidate: np.ma.MaskedArray,
    reference: np.ma.MaskedArray,
    active: np.ndarray,
    transform: rasterio.Affine,
) -> dict[str, object]:
    valid = (
        active
        & ~np.ma.getmaskarray(candidate)
        & ~np.ma.getmaskarray(reference)
    )
    delta_grid = np.asarray(candidate, dtype=np.float64) - np.asarray(
        reference, dtype=np.float64
    )
    delta = delta_grid[valid]
    changed = np.abs(delta) > 1.0e-9
    valid_rows, valid_cols = np.where(valid)
    minimum_index = int(np.argmin(delta))
    maximum_index = int(np.argmax(delta))

    def location(index: int) -> dict[str, float]:
        row = int(valid_rows[index])
        col = int(valid_cols[index])
        lon, lat = transform * (col + 0.5, row + 0.5)
        return {"longitude": float(lon), "latitude": float(lat)}

    return {
        "valid_cells": int(delta.size),
        "changed_cells": int(changed.sum()),
        "changed_fraction": float(changed.mean()),
        "mean_absolute_m": float(np.mean(np.abs(delta))),
        "p99_absolute_m": float(np.percentile(np.abs(delta), 99)),
        "minimum_m": float(delta.min()),
        "minimum_location": location(minimum_index),
        "maximum_m": float(delta.max()),
        "maximum_location": location(maximum_index),
        "lowered_cells": int(np.count_nonzero(delta < -1.0e-9)),
        "raised_cells": int(np.count_nonzero(delta > 1.0e-9)),
    }


def flow_summary(
    flow: np.ma.MaskedArray,
    baseline: np.ma.MaskedArray,
    active: np.ndarray,
    transform: rasterio.Affine,
    reference_downstream: np.ndarray | None = None,
) -> dict[str, object]:
    values = np.asarray(flow, dtype=np.int16)
    base_values = np.asarray(baseline, dtype=np.int16)
    invalid = active & ~np.isin(values, VALID_D8)
    common = (
        active
        & ~np.ma.getmaskarray(flow)
        & ~np.ma.getmaskarray(baseline)
    )
    unique, counts = np.unique(values[active], return_counts=True)
    result = {
        "invalid_active_cells": int(invalid.sum()),
        "direction_counts": {
            str(int(value)): int(count)
            for value, count in zip(unique, counts, strict=True)
        },
        "different_from_baseline_cells": int(
            np.count_nonzero(values[common] != base_values[common])
        ),
        "different_from_baseline_fraction": float(
            np.mean(values[common] != base_values[common])
        ),
    }
    gained = active & (values == 0) & (base_values != 0)
    lost = active & (values != 0) & (base_values == 0)

    def coordinates(selection: np.ndarray) -> list[dict[str, float]]:
        rows, cols = np.where(selection)
        locations = []
        for row, col in zip(rows, cols, strict=True):
            lon, lat = transform * (int(col) + 0.5, int(row) + 0.5)
            locations.append({"longitude": float(lon), "latitude": float(lat)})
        return locations

    result["outlets_gained_from_baseline"] = int(gained.sum())
    result["outlets_lost_from_baseline"] = int(lost.sum())
    result["outlets_gained_locations"] = coordinates(gained)
    result["outlets_lost_locations"] = coordinates(lost)
    result.update(build_topology(values, active, reference_downstream))
    return result


def main() -> None:
    args = parse_args()
    if args.output.exists():
        raise FileExistsError(f"refusing to overwrite {args.output}")
    original, transform = read_raster(args.original_dem)
    baseline_dem, baseline_transform = read_raster(args.baseline_dem)
    baseline_flow, flow_transform = read_raster(args.baseline_flow)
    if transform != baseline_transform or transform != flow_transform:
        raise ValueError("baseline rasters are not grid aligned")
    active = read_domain(args.domain, transform)
    if active.shape != original.shape:
        raise ValueError("domain and raster shapes differ")
    reference_downstream = None
    if args.reference_routing is not None:
        with netCDF4.Dataset(args.reference_routing) as ds:
            reference_downstream = np.ma.filled(
                ds["downstream"][:], -1
            ).astype(np.int64)[::-1]
        if reference_downstream.shape != active.shape:
            raise ValueError("reference routing and raster shapes differ")
    report: dict[str, object] = {
        "grid_shape": list(active.shape),
        "active_cells": int(active.sum()),
        "baseline": {
            "dem_vs_original": delta_summary(
                baseline_dem, original, active, transform
            ),
            "flow": flow_summary(
                baseline_flow,
                baseline_flow,
                active,
                transform,
                reference_downstream,
            ),
        },
        "candidates": {},
    }
    for name, dem_path, flow_path in args.candidate or []:
        dem, candidate_transform = read_raster(Path(dem_path))
        flow, candidate_flow_transform = read_raster(Path(flow_path))
        if candidate_transform != transform or candidate_flow_transform != transform:
            raise ValueError(f"{name} is not grid aligned with baseline")
        report["candidates"][name] = {
            "dem_vs_original": delta_summary(dem, original, active, transform),
            "dem_vs_baseline": delta_summary(
                dem, baseline_dem, active, transform
            ),
            "flow": flow_summary(
                flow, baseline_flow, active, transform, reference_downstream
            ),
        }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
