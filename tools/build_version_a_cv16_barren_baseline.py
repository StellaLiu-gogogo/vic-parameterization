#!/usr/bin/env python3
"""Replace Version-A domain donors with the approved natural barren baseline."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

import netCDF4
import numpy as np

from vic_parameter.human_impact.domain_reconciliation import normalize_composition
from build_version_a_cv16_reconciled import CLASS_NAMES, management_composition


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--natural-cv", type=Path, required=True)
    parser.add_argument("--domain", type=Path, required=True)
    parser.add_argument("--candidate-pattern", required=True)
    parser.add_argument("--split-pattern", required=True)
    parser.add_argument("--mirca-root", type=Path, required=True)
    parser.add_argument("--output-pattern", required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args()
    years = list(range(2003, 2023))
    outputs = [Path(args.output_pattern.format(year=year)) for year in years]
    if args.manifest.exists() or any(path.exists() for path in outputs):
        raise FileExistsError("refusing to overwrite Version-A v5 products")
    reports = []
    with netCDF4.Dataset(args.domain) as domain:
        area_mha = np.asarray(domain["area"][:], dtype=np.float64) / 1e10
    with netCDF4.Dataset(args.natural_cv) as natural_source:
        source_years = np.asarray(natural_source["year"][:], dtype=int)
        lat = np.asarray(natural_source["lat"][:]); lon = np.asarray(natural_source["lon"][:])
        for year, output in zip(years, outputs, strict=True):
            index = int(np.flatnonzero(source_years == year)[0])
            natural = np.ma.filled(natural_source["Cv"][index], 0).astype(np.float32)
            barren_fallback = np.ma.filled(natural_source["cv_barren_fallback_flag"][index], 255) == 1
            candidate_path = Path(args.candidate_pattern.format(year=year))
            split_path = Path(args.split_pattern.format(year=year))
            with netCDF4.Dataset(candidate_path) as source:
                old = np.ma.filled(source["Cv"][:], 0).astype(np.float32)
                requested = np.clip(np.ma.filled(source["requested_crop_fraction"][:], 0), 0, 1).astype(np.float32)
            with netCDF4.Dataset(split_path) as source:
                crop = np.ma.filled(source["crop_fraction"][:], 0).astype(np.float32)
            candidate_valid = old.sum(axis=0, dtype=np.float64) > 0
            active = natural.sum(axis=0, dtype=np.float64) > 0
            cv = np.zeros((16,) + active.shape, dtype=np.float32)
            cv[:11] = old[:11]; cv[11] = crop[0]; cv[12] = old[12]
            cv[13] = crop[1]; cv[14] = crop[2]; cv[15] = old[13]
            replace = active & (~candidate_valid | barren_fallback)
            ry, rx = np.nonzero(replace)
            management = management_composition(year, args.mirca_root)
            target_crop = management[:, ry, rx] * requested[ry, rx]
            unsupported = (target_crop.sum(axis=0) == 0) & (requested[ry, rx] > 0)
            target_crop[0, unsupported] = requested[ry[unsupported], rx[unsupported]]
            noncrop = np.concatenate((natural[:11], natural[12:14]), axis=0)[:, ry, rx]
            noncrop_norm, support = normalize_composition(noncrop)
            # A 100% natural crop cell has no non-crop residual source; use barren
            # only for its residual, rather than inventing another vegetation type.
            noncrop_norm[:, ~support] = 0
            noncrop_norm[12, ~support] = 1
            residual = np.maximum(0, 1 - target_crop.sum(axis=0)).astype(np.float32)
            cv[:, ry, rx] = 0
            cv[:11, ry, rx] = noncrop_norm[:11] * residual
            cv[12, ry, rx] = noncrop_norm[11] * residual
            cv[15, ry, rx] = noncrop_norm[12] * residual
            cv[11, ry, rx] = target_crop[0]
            cv[13, ry, rx] = target_crop[1]
            cv[14, ry, rx] = target_crop[2]
            cv[:, ~active] = np.nan
            closure = np.sum(cv[:, active], axis=0, dtype=np.float64)
            error = float(np.max(np.abs(closure - 1)))
            if error > 2e-6 or np.any(~np.isfinite(cv[:, active])) or np.any(cv[:, active] < 0):
                raise RuntimeError(f"{year}: v5 closure/finite QA failed")
            output.parent.mkdir(parents=True, exist_ok=True)
            partial = output.with_suffix(output.suffix + ".partial")
            try:
                with netCDF4.Dataset(partial, "w", format="NETCDF4") as target:
                    target.createDimension("veg_class", 16); target.createDimension("lat", len(lat)); target.createDimension("lon", len(lon))
                    classes = target.createVariable("veg_class", "i2", ("veg_class",)); classes[:] = np.arange(1, 17); classes.class_names = "|".join(CLASS_NAMES)
                    target.createVariable("lat", "f8", ("lat",))[:] = lat; target.createVariable("lon", "f8", ("lon",))[:] = lon
                    compression = {"zlib": True, "complevel": 4, "shuffle": True, "fletcher32": True}
                    target.createVariable("Cv", "f4", ("veg_class", "lat", "lon"), fill_value=np.nan, **compression)[:] = cv
                    nveg = np.sum(np.nan_to_num(cv[:15], nan=0) > 0, axis=0).astype(np.int16)
                    target.createVariable("Nveg", "i2", ("lat", "lon"), fill_value=-1, **compression)[:] = np.where(active, nveg, -1)
                    flag = target.createVariable("natural_barren_fallback_flag", "u1", ("lat", "lon"), fill_value=np.uint8(255), **compression)
                    flag[:] = np.where(active, barren_fallback, 255)
                    from_barren = target.createVariable("crop_from_numerical_barren_fraction", "f4", ("lat", "lon"), fill_value=np.nan, **compression)
                    # Assign sparse provenance explicitly because target_crop only spans replacement cells.
                    provenance = np.zeros(active.shape, dtype=np.float32); provenance[ry, rx] = np.where(barren_fallback[ry, rx], target_crop.sum(axis=0), 0)
                    from_barren[:] = np.where(active, provenance, np.nan)
                    target.title = "Human-impact Version A Cv16 using approved natural barren fallback baseline"
                    target.scientific_contract = "ordinary Candidate-L unchanged; numerical barren may become crop only where Candidate-L requested crop provides evidence"
                    target.year = year; target.natural_cv_source = str(args.natural_cv.resolve()); target.candidate_source = str(candidate_path.resolve())
                os.replace(partial, output)
            except BaseException:
                partial.unlink(missing_ok=True); raise
            crop_from_barren = np.zeros(active.shape, dtype=np.float32); crop_from_barren[ry, rx] = np.where(barren_fallback[ry, rx], target_crop.sum(axis=0), 0)
            reports.append({
                "year": year, "active_cells": int(active.sum()), "natural_barren_fallback_cells": int(barren_fallback.sum()),
                "replaced_cells": int(replace.sum()), "crop_from_numerical_barren_cells": int(np.sum(crop_from_barren > 0)),
                "crop_from_numerical_barren_fraction_sum": float(crop_from_barren.sum(dtype=np.float64)),
                "crop_from_numerical_barren_mha": float(np.sum(crop_from_barren * area_mha, dtype=np.float64)),
                "maximum_cv_closure_error": error, "output": str(output.resolve()),
            })
    payload = {"schema_version": 1, "status": "pass", "scientific_definition": "approved natural barren fallback baseline; evidence-based crop may occupy numerical barren", "years": reports}
    args.manifest.parent.mkdir(parents=True, exist_ok=True); args.manifest.write_text(json.dumps(payload, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
