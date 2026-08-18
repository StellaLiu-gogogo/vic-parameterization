#!/usr/bin/env python3
"""Expand an accepted Version A static component for Option 2 class 16."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
from pathlib import Path

import netCDF4
import numpy as np
from scipy.spatial import cKDTree


CLASS_FIELDS = (
    "LAI", "fcanopy", "albedo", "displacement", "veg_rough",
    "root_depth", "root_fract", "overstory", "rarc", "rmin", "RGL",
    "rad_atten", "wind_atten", "trunk_ratio", "wind_h",
)
EARTH_RADIUS_KM = 6371.0088


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def unit_sphere(lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
    latitude = np.deg2rad(np.asarray(lat, dtype=np.float64))
    longitude = np.deg2rad(np.asarray(lon, dtype=np.float64))
    cos_lat = np.cos(latitude)
    return np.column_stack((cos_lat * np.cos(longitude), cos_lat * np.sin(longitude), np.sin(latitude)))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--allocation", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    partial = args.output.with_suffix(args.output.suffix + ".partial")
    if args.output.exists() or args.manifest.exists() or partial.exists():
        raise FileExistsError("refusing to overwrite Option 2 static vegetation product")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(args.source, partial)
    unresolved: dict[str, int] = {}
    try:
        with netCDF4.Dataset(args.source) as source, netCDF4.Dataset(args.allocation) as allocation, netCDF4.Dataset(partial, "r+") as target:
            old_cv = np.ma.filled(source["Cv"][15], 0)
            new_cv = np.ma.filled(allocation["Cv"][15], 0)
            donors = old_cv > 0
            added = (new_cv > 0) & ~donors
            if not np.any(donors) or not np.any(added):
                raise RuntimeError("expected both existing donors and newly allocated class-16 cells")
            lat = np.asarray(source["lat"][:], dtype=np.float64)
            lon = np.asarray(source["lon"][:], dtype=np.float64)
            donor_y, donor_x = np.nonzero(donors)
            target_y, target_x = np.nonzero(added)
            donor_points = unit_sphere(lat[donor_y], lon[donor_x])
            target_points = unit_sphere(lat[target_y], lon[target_x])
            chord, nearest = cKDTree(donor_points).query(target_points, workers=args.workers)
            selected_y, selected_x = donor_y[nearest], donor_x[nearest]
            distance = 2 * EARTH_RADIUS_KM * np.arcsin(np.minimum(chord / 2, 1))

            target["Cv"][:] = allocation["Cv"][:]
            target["Nveg"][:] = allocation["Nveg"][:]
            target["class_union_bits"][:] = allocation["class_union_bits"][:]
            for name in CLASS_FIELDS:
                variable = target[name]
                values = np.ma.filled(variable[15], np.nan)
                if values.ndim == 2:
                    values[target_y, target_x] = values[selected_y, selected_x]
                    finite = np.isfinite(values[target_y, target_x])
                elif values.ndim == 3:
                    values[:, target_y, target_x] = values[:, selected_y, selected_x]
                    finite = np.all(np.isfinite(values[:, target_y, target_x]), axis=0)
                else:
                    raise ValueError(f"unexpected class-16 dimensions for {name}: {values.shape}")
                variable[15] = values
                unresolved[name] = int((~finite).sum())
                target.sync()
            provenance = target.createVariable(
                "option2_class16_donor_distance_km", "f4", ("lat", "lon"),
                fill_value=np.nan, zlib=True, complevel=4, shuffle=True,
            )
            distance_field = np.full(added.shape, np.nan, dtype=np.float32)
            distance_field[target_y, target_x] = distance
            provenance[:] = distance_field
            provenance.long_name = "great-circle distance to nearest existing class-16 static-parameter donor"
            target.product_status = "Option 2 expanded-union static vegetation candidate; pending independent QA"
            target.option2_allocation_source = str(args.allocation.resolve())
            target.option2_class16_fill_rule = "nearest existing accepted-v4 class-16 tile on unit sphere"
            closure = np.sum(np.asarray(target["Cv"][:], dtype=np.float64), axis=0)
            active = np.asarray(target["Nveg"][:]) >= 0
            maximum_closure_error = float(np.max(np.abs(closure[active] - 1), initial=0))
        os.replace(partial, args.output)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise

    passed = maximum_closure_error <= 1e-12 and not any(unresolved.values())
    payload = {
        "schema_version": 1, "status": "pass" if passed else "fail",
        "existing_class16_donor_cells": int(donors.sum()),
        "newly_allocated_class16_cells": int(added.sum()),
        "donor_distance_km": {
            "maximum": float(distance.max(initial=0)),
            "mean": float(distance.mean()),
            "p99": float(np.quantile(distance, 0.99)),
        },
        "maximum_cv_closure_error": maximum_closure_error,
        "unresolved_added_class16_values": unresolved,
        "source": {"path": str(args.source.resolve()), "sha256": sha256(args.source)},
        "allocation": {"path": str(args.allocation.resolve()), "sha256": sha256(args.allocation)},
        "output": {"path": str(args.output.resolve()), "sha256": sha256(args.output)},
    }
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    args.manifest.write_text(json.dumps(payload, indent=2) + "\n")
    print(json.dumps(payload, indent=2))
    if not passed:
        raise RuntimeError("Option 2 static vegetation expansion failed QA")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
