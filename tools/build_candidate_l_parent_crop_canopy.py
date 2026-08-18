#!/usr/bin/env python3
"""Build the A1 dynamic parent-crop canopy candidate on Candidate-L footprints."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
from uuid import uuid4

import netCDF4
import numpy as np

from vic_parameter.human_impact.crop_canopy import (
    PROV_FORMAL_DYNAMIC,
    extend_crop_month,
)

PRODUCTS = ("lai", "fcanopy", "albedo")


def _read(variable, key) -> np.ndarray:
    return np.ma.asarray(variable[key]).astype("float32").filled(np.nan)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(8 * 1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    for product in PRODUCTS:
        parser.add_argument(f"--{product}-dynamic", type=Path, required=True)
        parser.add_argument(f"--{product}-static", type=Path, required=True)
    parser.add_argument("--candidate-pattern", required=True)
    parser.add_argument(
        "--crop-class-indices",
        default="11",
        help="comma-separated zero-based Cv class indices used to define crop activity",
    )
    parser.add_argument(
        "--target-mode",
        choices=("annual", "union"),
        default="annual",
        help="write only each year's active crop cells or all 2003--2022 union cells",
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--neighbor-limit-km", type=float, default=500.0)
    parser.add_argument("--latitude-band-degrees", type=float, default=5.0)
    args = parser.parse_args()
    if args.output.exists() or args.manifest.exists():
        raise FileExistsError("refusing to overwrite A1 candidate")

    dynamic_paths = {name: getattr(args, f"{name}_dynamic") for name in PRODUCTS}
    static_paths = {name: getattr(args, f"{name}_static") for name in PRODUCTS}
    candidate_paths = [Path(args.candidate_pattern.format(year=year)) for year in range(2003, 2023)]
    crop_class_indices = np.array([int(item) for item in args.crop_class_indices.split(",")], dtype=int)
    if crop_class_indices.size == 0 or np.any((crop_class_indices < 0) | (crop_class_indices >= 16)):
        raise ValueError("crop class indices must be in [0, 15]")
    token = uuid4().hex
    temporary = args.output.with_name(f".{args.output.name}.{token}.tmp.nc")
    roots = []
    counts = {name: np.zeros(6, dtype="int64") for name in PRODUCTS}
    try:
        dynamic = {name: netCDF4.Dataset(path) for name, path in dynamic_paths.items()}
        static = {name: netCDF4.Dataset(path) for name, path in static_paths.items()}
        roots.extend(dynamic.values()); roots.extend(static.values())
        lat = np.asarray(dynamic["lai"]["lat"][:]); lon = np.asarray(dynamic["lai"]["lon"][:])
        for ds in list(dynamic.values()) + list(static.values()):
            if not np.array_equal(lat, ds["lat"][:]) or not np.array_equal(lon, ds["lon"][:]):
                raise ValueError("vegetation coordinates differ")

        annual_active = []
        union = np.zeros((len(lat), len(lon)), dtype=bool)
        for path in candidate_paths:
            with netCDF4.Dataset(path) as source:
                crop = np.nansum(_read(source["Cv"], crop_class_indices), axis=0)
            active = np.isfinite(crop) & (crop > 0)
            annual_active.append(active); union |= active

        args.output.parent.mkdir(parents=True, exist_ok=True)
        out = netCDF4.Dataset(temporary, "w", format="NETCDF4")
        roots.append(out)
        out.createDimension("time", 240); out.createDimension("month", 12)
        out.createDimension("lat", len(lat)); out.createDimension("lon", len(lon))
        time = out.createVariable("time", "i4", ("time",)); time[:] = dynamic["lai"]["time"][:]
        for attr in dynamic["lai"]["time"].ncattrs():
            if attr != "_FillValue": time.setncattr(attr, dynamic["lai"]["time"].getncattr(attr))
        out.createVariable("month", "i1", ("month",))[:] = np.arange(1, 13)
        out.createVariable("lat", "f8", ("lat",))[:] = lat
        out.createVariable("lon", "f8", ("lon",))[:] = lon
        dynamic_kwargs = dict(zlib=True, complevel=4, shuffle=True, fletcher32=True, chunksizes=(1, 120, 240))
        static_kwargs = dict(zlib=True, complevel=4, shuffle=True, fletcher32=True, chunksizes=(1, 120, 240))
        output_vars = {}; provenance_vars = {}; distance_vars = {}
        for name in PRODUCTS:
            output_vars[name] = out.createVariable(name, "f4", ("time", "lat", "lon"), fill_value=np.nan, **dynamic_kwargs)
            output_vars[name].units = "1" if name != "lai" else "m2 m-2"
            provenance_vars[name] = out.createVariable(f"{name}_provenance", "u1", ("time", "lat", "lon"), fill_value=np.uint8(255), **dynamic_kwargs)
            provenance_vars[name].flag_values = np.arange(6, dtype="u1")
            provenance_vars[name].flag_meanings = "inactive formal_dynamic formal_static_same_cell nearest_formal_crop_500km formal_crop_5degree_latitude_band global_formal_crop_month"
            distance_vars[name] = out.createVariable(f"{name}_nearest_crop_distance_km", "f4", ("month", "lat", "lon"), fill_value=np.nan, **static_kwargs)
            distance_vars[name].units = "km"

        fallback = {name: [] for name in PRODUCTS}
        fallback_provenance = {name: [] for name in PRODUCTS}
        for month in range(12):
            for name in PRODUCTS:
                field = _read(static[name][name], (month, 11))
                filled, provenance, distance = extend_crop_month(
                    field, union, lat, lon,
                    neighbor_limit_km=args.neighbor_limit_km,
                    latitude_band_degrees=args.latitude_band_degrees,
                )
                fallback[name].append(filled)
                fallback_provenance[name].append(provenance)
                distance_vars[name][month] = distance
            out.sync()

        for year_index, active in enumerate(annual_active):
            target_active = union if args.target_mode == "union" else active
            for month in range(12):
                time_index = year_index * 12 + month
                for name in PRODUCTS:
                    formal = _read(dynamic[name][name], (time_index, 11))
                    direct = target_active & np.isfinite(formal)
                    result = np.where(direct, formal, fallback[name][month])
                    result = np.where(target_active, result, np.nan).astype("float32")
                    provenance = np.where(direct, PROV_FORMAL_DYNAMIC, fallback_provenance[name][month])
                    provenance = np.where(target_active, provenance, 0).astype("uint8")
                    if np.any(target_active & ~np.isfinite(result)):
                        raise RuntimeError(f"unresolved {name} at {2003 + year_index}-{month + 1:02d}")
                    output_vars[name][time_index] = result
                    provenance_vars[name][time_index] = provenance
                    counts[name] += np.bincount(provenance[target_active], minlength=6)
            out.sync()
        out.product_status = "A1 parent-crop canopy candidate; scientific acceptance pending"
        out.crop_class_source = "formally accepted VIC14 class 12 only"
        out.target_footprint = f"{args.target_mode} crop fraction > 0 from zero-based Cv indices {crop_class_indices.tolist()}"
        out.gapfill_order = "formal dynamic; formal static same cell; nearest formal crop <=500 km; 5-degree latitude-band median; global formal crop month median"
        out.neighbor_limit_km = args.neighbor_limit_km
        out.latitude_band_degrees = args.latitude_band_degrees
        out.close(); roots.remove(out)
        for root in roots: root.close()
        roots.clear()
        os.replace(temporary, args.output)
        payload = {
            "schema_version": 1,
            "status": "A1_parent_crop_canopy_candidate_complete",
            "scientific_status": "candidate_pending_distance_and_spatial_QA",
            "neighbor_limit_km": args.neighbor_limit_km,
            "latitude_band_degrees": args.latitude_band_degrees,
            "target_mode": args.target_mode,
            "crop_class_indices": crop_class_indices.tolist(),
            "provenance_counts": {name: value.tolist() for name, value in counts.items()},
            "sources": {name: {"dynamic": str(dynamic_paths[name].resolve()), "static": str(static_paths[name].resolve())} for name in PRODUCTS},
            "output": {"path": str(args.output.resolve()), "sha256": _sha256(args.output)},
        }
        args.manifest.parent.mkdir(parents=True, exist_ok=True)
        args.manifest.write_text(json.dumps(payload, indent=2) + "\n")
    except BaseException:
        for root in roots:
            try: root.close()
            except Exception: pass
        temporary.unlink(missing_ok=True)
        raise
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
