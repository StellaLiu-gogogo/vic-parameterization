#!/usr/bin/env python3
"""Measure nearest same-class/month climatology distance for unresolved albedo."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from uuid import uuid4

import netCDF4
import numpy as np
from scipy.spatial import cKDTree


EARTH_RADIUS_KM = 6371.0088
THRESHOLDS_KM = np.array([25.0, 50.0, 100.0, 250.0, 500.0])


def lonlat_to_unit_xyz(lon: np.ndarray, lat: np.ndarray) -> np.ndarray:
    lon_r = np.deg2rad(lon); lat_r = np.deg2rad(lat)
    cos_lat = np.cos(lat_r)
    return np.column_stack((cos_lat * np.cos(lon_r), cos_lat * np.sin(lon_r), np.sin(lat_r)))


def chord_to_km(chord: np.ndarray) -> np.ndarray:
    return 2 * EARTH_RADIUS_KM * np.arcsin(np.clip(chord / 2, 0, 1))


def cumulative_weighted_counts(distances: np.ndarray, weights: np.ndarray,
                               thresholds: np.ndarray = THRESHOLDS_KM) -> np.ndarray:
    return np.asarray([weights[distances <= threshold].sum() for threshold in thresholds], dtype="i8")


def _read(variable, key) -> np.ndarray:
    return np.ma.asarray(variable[key]).astype("float32").filled(np.nan)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dynamic", type=Path, required=True)
    parser.add_argument("--static", type=Path, required=True)
    parser.add_argument("--cv", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"refusing to overwrite {args.output}")

    counts = np.zeros((12, 14, len(THRESHOLDS_KM)), dtype="i8")
    unresolved = np.zeros((12, 14), dtype="i8")
    target_cells = np.zeros((12, 14), dtype="i8")
    donor_cells = np.zeros((12, 14), dtype="i8")
    nearest_km = {"p50": np.full((12, 14), np.nan), "p90": np.full((12, 14), np.nan), "max": np.full((12, 14), np.nan)}

    with netCDF4.Dataset(args.dynamic) as dynamic, netCDF4.Dataset(args.static) as static, netCDF4.Dataset(args.cv) as cv:
        lat = np.asarray(dynamic["lat"][:]); lon = np.asarray(dynamic["lon"][:])
        lon2d, lat2d = np.meshgrid(lon, lat)
        for month in range(12):
            times = np.arange(month, 240, 12)
            for klass in range(14):
                climate = _read(static["albedo_wsa_usable"], (month, klass, slice(None), slice(None)))
                donors = np.isfinite(climate)
                donor_cells[month, klass] = int(donors.sum())
                strict = _read(dynamic["albedo_wsa_strict"], (times, klass, slice(None), slice(None)))
                usable = _read(dynamic["albedo_wsa_usable"], (times, klass, slice(None), slice(None)))
                cv_class = _read(cv["Cv"], (slice(None), klass, slice(None), slice(None)))
                active = np.isfinite(cv_class) & (cv_class > 0)
                missing = active & ~np.isfinite(strict) & ~np.isfinite(usable) & ~donors[None]
                weights = missing.sum(axis=0, dtype="u1")
                targets = weights > 0
                unresolved[month, klass] = int(weights.sum())
                target_cells[month, klass] = int(targets.sum())
                if not targets.any():
                    continue
                if not donors.any():
                    continue
                donor_xyz = lonlat_to_unit_xyz(lon2d[donors], lat2d[donors])
                target_xyz = lonlat_to_unit_xyz(lon2d[targets], lat2d[targets])
                chord, _ = cKDTree(donor_xyz).query(target_xyz, k=1, workers=-1)
                distance = chord_to_km(chord)
                target_weights = weights[targets].astype("i8")
                counts[month, klass] = cumulative_weighted_counts(distance, target_weights)
                order = np.argsort(distance)
                sorted_distance = distance[order]; cumulative = np.cumsum(target_weights[order])
                total = cumulative[-1]
                for label, quantile in (("p50", 0.5), ("p90", 0.9)):
                    nearest_km[label][month, klass] = float(sorted_distance[np.searchsorted(cumulative, total * quantile)])
                nearest_km["max"][month, klass] = float(distance.max())
                print(json.dumps({"month": month + 1, "class": klass + 1, "unresolved": int(unresolved[month, klass]),
                                  "within_500km": int(counts[month, klass, -1])}), flush=True)

    total = int(unresolved.sum())
    cumulative = counts.sum(axis=(0, 1))
    payload = {
        "schema_version": 1,
        "status": "neighbor_availability_diagnostic_only_no_fill_applied",
        "distance_method": "nearest donor on unit sphere; great-circle distance; longitude wraps naturally",
        "thresholds_km": THRESHOLDS_KM.tolist(),
        "unresolved_occurrences": total,
        "cumulative_fillable_occurrences": cumulative.tolist(),
        "cumulative_fillable_fraction_of_unresolved": (cumulative / total).tolist(),
        "by_month_class_unresolved": unresolved.tolist(),
        "by_month_class_target_cells": target_cells.tolist(),
        "by_month_class_donor_cells": donor_cells.tolist(),
        "by_month_class_cumulative_fillable": counts.tolist(),
        "weighted_nearest_distance_km": {key: value.tolist() for key, value in nearest_km.items()},
        "inputs": {"dynamic": str(args.dynamic.resolve()), "static": str(args.static.resolve()), "cv": str(args.cv.resolve())},
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_name(f".{args.output.name}.{uuid4().hex}.tmp")
    temporary.write_text(json.dumps(payload, indent=2) + "\n")
    os.replace(temporary, args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
