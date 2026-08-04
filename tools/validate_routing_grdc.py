#!/usr/bin/env python3
"""Compare routing topology candidates against GRDC location and basin area."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import netCDF4
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from vic_parameter.routing_validation import accumulate_upstream_area, haversine_km


EARTH_RADIUS_KM = 6371.0


def xyz(lon: np.ndarray, lat: np.ndarray) -> np.ndarray:
    lon_r = np.deg2rad(lon)
    lat_r = np.deg2rad(lat)
    return np.column_stack(
        (np.cos(lat_r) * np.cos(lon_r), np.cos(lat_r) * np.sin(lon_r), np.sin(lat_r))
    )


def load_graph(path: Path, area_reference: Path) -> dict[str, np.ndarray]:
    with netCDF4.Dataset(path) as ds:
        lat = np.asarray(ds["lat"][:], dtype=np.float64)
        lon = np.asarray(ds["lon"][:], dtype=np.float64)
        ids = np.ma.filled(ds["downstream_id"][:], -1).astype(np.int64)
        downstream = np.ma.filled(ds["downstream"][:], -1).astype(np.int64)
    active = ids > 0
    active_ids = ids[active]
    order = np.argsort(active_ids)
    sorted_ids = active_ids[order]
    positions = np.searchsorted(sorted_ids, downstream[active])
    if np.any(positions >= sorted_ids.size) or np.any(sorted_ids[positions] != downstream[active]):
        raise ValueError(f"{path}: downstream ID outside active set")
    downstream_index = order[positions]
    # Convert from sorted-ID position to original active-array position.
    inverse = np.empty(order.size, dtype=np.int64)
    inverse[order] = np.arange(order.size)
    downstream_index = order[positions]

    with netCDF4.Dataset(area_reference) as ds:
        area_grid = np.ma.filled(ds["cell_area"][:], np.nan).astype(np.float64) / 1.0e6
    if area_grid.shape != ids.shape:
        raise ValueError("area reference grid differs")
    area = area_grid[active]
    upstream = accumulate_upstream_area(downstream_index, area)
    rows, cols = np.where(active)
    return {
        "ids": active_ids,
        "downstream_index": downstream_index,
        "cell_area": area,
        "upstream_area": upstream,
        "lat": lat[rows],
        "lon": lon[cols],
    }


def summarize(values: np.ndarray) -> dict[str, float | int | None]:
    values = np.asarray(values, dtype=np.float64)
    values = values[np.isfinite(values)]
    if not values.size:
        return {"n": 0, "median": None, "p25": None, "p75": None, "p90": None, "p95": None}
    return {
        "n": int(values.size),
        "median": float(np.median(values)),
        "p25": float(np.quantile(values, 0.25)),
        "p75": float(np.quantile(values, 0.75)),
        "p90": float(np.quantile(values, 0.90)),
        "p95": float(np.quantile(values, 0.95)),
    }


def validate_candidate(
    name: str,
    path: Path,
    graph: dict[str, np.ndarray],
    stations: pd.DataFrame,
    thresholds: list[float],
    radius_km: float,
    output_dir: Path,
) -> dict:
    station_points = xyz(stations["long"].to_numpy(), stations["lat"].to_numpy())
    radius_chord = 2 * np.sin(radius_km / (2 * EARTH_RADIUS_KM))
    summaries = {}
    downstream = graph["downstream_index"]
    nonself = downstream != np.arange(downstream.size)
    monotonic_violations = int(
        (graph["upstream_area"][downstream[nonself]] + 1e-9 < graph["upstream_area"][nonself]).sum()
    )
    for threshold in thresholds:
        stream = graph["upstream_area"] >= threshold
        stream_indices = np.flatnonzero(stream)
        tree = cKDTree(xyz(graph["lon"][stream], graph["lat"][stream]))
        nearest_chord, nearest_local = tree.query(station_points, k=1)
        nearest_distance = 2 * EARTH_RADIUS_KM * np.arcsin(np.minimum(nearest_chord / 2, 1))
        nearest_indices = stream_indices[nearest_local]
        nearest_area = graph["upstream_area"][nearest_indices]
        neighborhoods = tree.query_ball_point(station_points, radius_chord)
        records = []
        observed = stations["area"].to_numpy(dtype=np.float64)
        for row_index, local_candidates in enumerate(neighborhoods):
            record = stations.iloc[row_index].to_dict()
            record.update(
                candidate=name,
                threshold_km2=threshold,
                nearest_distance_km=float(nearest_distance[row_index]),
                nearest_modeled_area_km2=float(nearest_area[row_index]),
                nearest_relative_area_error=(
                    float((nearest_area[row_index] - observed[row_index]) / observed[row_index])
                    if np.isfinite(observed[row_index]) and observed[row_index] > 0 else np.nan
                ),
                nearest_absolute_relative_area_error=(
                    float(abs((nearest_area[row_index] - observed[row_index]) / observed[row_index]))
                    if np.isfinite(observed[row_index]) and observed[row_index] > 0 else np.nan
                ),
                matched=False,
                matched_distance_km=np.nan,
                modeled_area_km2=np.nan,
                relative_area_error=np.nan,
                absolute_relative_area_error=np.nan,
            )
            if local_candidates and np.isfinite(observed[row_index]) and observed[row_index] > 0:
                candidate_indices = stream_indices[np.asarray(local_candidates, dtype=np.int64)]
                distance = haversine_km(
                    stations.iloc[row_index]["long"], stations.iloc[row_index]["lat"],
                    graph["lon"][candidate_indices], graph["lat"][candidate_indices],
                )
                area = graph["upstream_area"][candidate_indices]
                score = np.abs(np.log(area / observed[row_index]))
                selected = np.lexsort((graph["ids"][candidate_indices], distance, score))[0]
                modeled = float(area[selected])
                relative = (modeled - observed[row_index]) / observed[row_index]
                record.update(
                    matched=True,
                    matched_distance_km=float(distance[selected]),
                    modeled_area_km2=modeled,
                    relative_area_error=float(relative),
                    absolute_relative_area_error=float(abs(relative)),
                )
            records.append(record)
        frame = pd.DataFrame(records)
        tag = str(threshold).replace(".", "p")
        frame.to_csv(output_dir / f"grdc_{name}_threshold_{tag}km2.csv", index=False)
        summaries[str(threshold)] = {
            "stations": int(len(frame)),
            "matched": int(frame["matched"].sum()),
            "nearest_distance_km": summarize(frame["nearest_distance_km"].to_numpy()),
            "nearest_absolute_relative_area_error": summarize(
                frame["nearest_absolute_relative_area_error"].to_numpy()
            ),
            "absolute_relative_area_error": summarize(frame["absolute_relative_area_error"].to_numpy()),
            "matched_distance_km": summarize(frame["matched_distance_km"].to_numpy()),
        }
    return {
        "path": str(path),
        "active_cells": int(graph["ids"].size),
        "self_links": int((downstream == np.arange(downstream.size)).sum()),
        "upstream_area_monotonic_violations": monotonic_violations,
        "maximum_upstream_area_km2": float(graph["upstream_area"].max()),
        "thresholds": summaries,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate", action="append", required=True, help="NAME=PATH")
    parser.add_argument("--area-reference", type=Path, required=True)
    parser.add_argument("--stations", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--thresholds", default="100,500,1000")
    parser.add_argument("--search-radius-km", type=float, default=100.0)
    args = parser.parse_args()
    if args.output_dir.exists():
        raise FileExistsError(f"refusing to overwrite {args.output_dir}")
    args.output_dir.mkdir(parents=True)
    thresholds = [float(value) for value in args.thresholds.split(",")]
    stations = pd.read_csv(args.stations)
    stations = stations.dropna(subset=["grdc_no", "lat", "long", "area"]).copy()
    stations = stations[(stations["area"] > 0) & stations["lat"].between(-56, 84)]
    report = {
        "station_source": str(args.stations),
        "station_count": int(len(stations)),
        "search_radius_km": args.search_radius_km,
        "thresholds_km2": thresholds,
        "candidates": {},
    }
    for specification in args.candidate:
        name, raw_path = specification.split("=", 1)
        path = Path(raw_path)
        graph = load_graph(path, args.area_reference)
        report["candidates"][name] = validate_candidate(
            name, path, graph, stations, thresholds, args.search_radius_km, args.output_dir
        )
    (args.output_dir / "grdc_routing_validation_summary.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
