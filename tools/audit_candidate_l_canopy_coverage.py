#!/usr/bin/env python3
"""Audit formal VIC-14 crop-canopy coverage on annual Candidate-L footprints."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
from uuid import uuid4

import netCDF4
import numpy as np

from vic_parameter.human_impact.crop_canopy import cell_area_km2


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(8 * 1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def _read(variable, key) -> np.ndarray:
    return np.ma.asarray(variable[key]).astype("float32").filled(np.nan)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--lai-dynamic", type=Path, required=True)
    parser.add_argument("--lai-static", type=Path, required=True)
    parser.add_argument("--fcanopy-dynamic", type=Path, required=True)
    parser.add_argument("--fcanopy-static", type=Path, required=True)
    parser.add_argument("--albedo-dynamic", type=Path, required=True)
    parser.add_argument("--albedo-static", type=Path, required=True)
    parser.add_argument("--candidate-pattern", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists() or args.manifest.exists():
        raise FileExistsError("refusing to overwrite A0 output")

    dynamic_paths = [args.lai_dynamic, args.fcanopy_dynamic, args.albedo_dynamic]
    static_paths = [args.lai_static, args.fcanopy_static, args.albedo_static]
    candidate_paths = [Path(args.candidate_pattern.format(year=year)) for year in range(2003, 2023)]
    token = uuid4().hex
    temporary = args.output.with_name(f".{args.output.name}.{token}.tmp.nc")
    summaries = []
    try:
        with (
            netCDF4.Dataset(dynamic_paths[0]) as lai_d,
            netCDF4.Dataset(dynamic_paths[1]) as fcanopy_d,
            netCDF4.Dataset(dynamic_paths[2]) as albedo_d,
            netCDF4.Dataset(static_paths[0]) as lai_s,
            netCDF4.Dataset(static_paths[1]) as fcanopy_s,
            netCDF4.Dataset(static_paths[2]) as albedo_s,
        ):
            datasets = (lai_d, fcanopy_d, albedo_d, lai_s, fcanopy_s, albedo_s)
            lat = np.asarray(lai_d["lat"][:]); lon = np.asarray(lai_d["lon"][:])
            if any(not np.array_equal(lat, ds["lat"][:]) or not np.array_equal(lon, ds["lon"][:]) for ds in datasets[1:]):
                raise ValueError("formal vegetation coordinates differ")
            static_complete = np.ones((len(lat), len(lon)), dtype=bool)
            for ds, name in ((lai_s, "lai"), (fcanopy_s, "fcanopy"), (albedo_s, "albedo")):
                static_complete &= np.all(np.isfinite(_read(ds[name], (slice(None), 11))), axis=0)
            area = cell_area_km2(lat, lon)

            args.output.parent.mkdir(parents=True, exist_ok=True)
            out = netCDF4.Dataset(temporary, "w", format="NETCDF4")
            out.createDimension("year", 20); out.createDimension("lat", len(lat)); out.createDimension("lon", len(lon))
            out.createVariable("year", "i2", ("year",))[:] = np.arange(2003, 2023)
            out.createVariable("lat", "f8", ("lat",))[:] = lat
            out.createVariable("lon", "f8", ("lon",))[:] = lon
            kwargs = dict(zlib=True, complevel=4, shuffle=True, fletcher32=True, chunksizes=(1, 120, 240))
            category = out.createVariable("coverage_category", "u1", ("year", "lat", "lon"), fill_value=np.uint8(255), **kwargs)
            category.flag_values = np.arange(4, dtype="u1")
            category.flag_meanings = "inactive formal_dynamic_complete formal_static_same_cell spatial_extension_required"
            crop_out = out.createVariable("candidate_crop_fraction", "f4", ("year", "lat", "lon"), fill_value=np.nan, **kwargs)
            crop_out.units = "1"

            for index, (year, candidate_path) in enumerate(zip(range(2003, 2023), candidate_paths)):
                with netCDF4.Dataset(candidate_path) as candidate:
                    if not np.array_equal(lat, candidate["lat"][:]) or not np.array_equal(lon, candidate["lon"][:]):
                        raise ValueError(f"candidate coordinates differ: {candidate_path}")
                    crop = _read(candidate["Cv"], 11)
                active = np.isfinite(crop) & (crop > 0)
                current_complete = active.copy()
                times = slice(index * 12, (index + 1) * 12)
                for ds, name in ((lai_d, "lai"), (fcanopy_d, "fcanopy"), (albedo_d, "albedo")):
                    current_complete &= np.all(np.isfinite(_read(ds[name], (times, 11))), axis=0)
                same_cell = active & ~current_complete & static_complete
                spatial = active & ~current_complete & ~static_complete
                code = np.zeros(active.shape, dtype="u1")
                code[current_complete] = 1; code[same_cell] = 2; code[spatial] = 3
                category[index] = code; crop_out[index] = np.where(active, crop, np.nan)
                total_crop_km2 = float(np.sum(crop[active] * area[active]))
                summaries.append({
                    "year": year,
                    "active_cells": int(active.sum()),
                    "candidate_crop_area_mha": total_crop_km2 / 1e4,
                    "formal_dynamic_complete_cells": int(current_complete.sum()),
                    "formal_dynamic_complete_crop_area_mha": float(np.sum(crop[current_complete] * area[current_complete])) / 1e4,
                    "formal_static_same_cell_cells": int(same_cell.sum()),
                    "formal_static_same_cell_crop_area_mha": float(np.sum(crop[same_cell] * area[same_cell])) / 1e4,
                    "spatial_extension_cells": int(spatial.sum()),
                    "spatial_extension_crop_area_mha": float(np.sum(crop[spatial] * area[spatial])) / 1e4,
                })
                out.sync()
            out.product_status = "A0 diagnostic; not a VIC parameter product"
            out.close()
        os.replace(temporary, args.output)
        payload = {
            "schema_version": 1,
            "status": "A0_candidate_l_canopy_coverage_complete",
            "crop_class": 12,
            "coverage_categories": {"0": "inactive", "1": "formal dynamic complete", "2": "formal static same cell", "3": "spatial extension required"},
            "inputs": {str(path): _sha256(path) for path in dynamic_paths + static_paths},
            "candidate_pattern": str(Path(args.candidate_pattern).resolve()),
            "annual_summary": summaries,
            "output": {"path": str(args.output.resolve()), "sha256": _sha256(args.output)},
        }
        args.manifest.parent.mkdir(parents=True, exist_ok=True)
        args.manifest.write_text(json.dumps(payload, indent=2) + "\n")
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
