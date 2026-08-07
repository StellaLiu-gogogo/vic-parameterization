#!/usr/bin/env python3
"""Replace no-MIRCA-support MODIS crop with a synthetic natural counterfactual."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from netCDF4 import Dataset
from scipy.ndimage import distance_transform_edt


NATURAL = tuple(range(11)) + (13,)  # VIC classes 1-11 and 14; zero-based indices.
CROP = 11
URBAN = 12


def nearest_natural_composition(cv: np.ndarray, donor: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    padded = np.concatenate((donor, donor, donor), axis=1)
    distance, indices = distance_transform_edt(~padded, return_indices=True)
    width = donor.shape[1]
    rows = indices[0, :, width : 2 * width]
    cols = indices[1, :, width : 2 * width] % width
    natural = cv[list(NATURAL)][:, rows, cols]
    total = natural.sum(axis=0)
    natural /= total
    return natural.astype(np.float32), distance[:, width : 2 * width].astype(np.float32)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--year", type=int, required=True)
    parser.add_argument("--candidate-root", type=Path, required=True)
    parser.add_argument("--main-root", type=Path, required=True)
    parser.add_argument("--domain", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--summary", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists() or args.summary.exists():
        raise FileExistsError("refusing to overwrite synthetic sensitivity product")
    candidate_path = args.candidate_root / f"MODIS_MIRCA_v2_candidate_L_{args.year}_VIC14_domain_nogl.nc"
    main_path = args.main_root / f"MIRCA-OS_v2_candidate_L_crop_split_{args.year}_5min_domain_nogl.nc"
    with Dataset(candidate_path) as source:
        lat = np.asarray(source["lat"][:]); lon = np.asarray(source["lon"][:])
        cv = np.ma.filled(source["Cv"][:], 0).astype(np.float32)
    with Dataset(main_path) as source:
        split = np.ma.filled(source["crop_fraction"][:], 0).astype(np.float32)
        fallback = np.ma.filled(source["rainfed_fallback_fraction"][:], 0).astype(np.float32)
    with Dataset(args.domain) as domain:
        active = np.ma.filled(domain["mask"][:], 0) > 0
        area_ha = np.asarray(domain["area"][:], dtype=np.float64) / 1e4
    target_mask = active & (fallback > 0)
    natural_pool = cv[list(NATURAL)].sum(axis=0)
    local = target_mask & (natural_pool > 1e-7)
    nearest = target_mask & ~local
    donor = active & (natural_pool > 1e-7)
    nearest_composition, nearest_distance = nearest_natural_composition(cv, donor)
    output_cv = cv.copy()
    local_composition = np.zeros((len(NATURAL),) + target_mask.shape, dtype=np.float32)
    np.divide(cv[list(NATURAL)], natural_pool, out=local_composition, where=natural_pool > 1e-7)
    removed = output_cv[CROP].copy()
    for index, veg_index in enumerate(NATURAL):
        output_cv[veg_index, local] += removed[local] * local_composition[index, local]
        output_cv[veg_index, nearest] += removed[nearest] * nearest_composition[index, nearest]
    output_cv[CROP, target_mask] = 0
    sensitivity_split = split.copy()
    sensitivity_split[0, target_mask] -= fallback[target_mask]
    sensitivity_split = np.maximum(sensitivity_split, 0)
    method = np.zeros(target_mask.shape, dtype=np.int8)
    method[local] = 1; method[nearest] = 2
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with Dataset(args.output, "w", format="NETCDF4") as target:
        target.createDimension("veg_class", 14); target.createDimension("crop_management", 3)
        target.createDimension("lat", lat.size); target.createDimension("lon", lon.size)
        target.createVariable("veg_class", "i2", ("veg_class",))[:] = np.arange(1, 15)
        target.createVariable("crop_management", "i1", ("crop_management",))[:] = (1, 2, 3)
        target.createVariable("lat", "f8", ("lat",))[:] = lat; target.createVariable("lon", "f8", ("lon",))[:] = lon
        compression = {"zlib": True, "complevel": 4, "shuffle": True, "fletcher32": True}
        target.createVariable("Cv", "f4", ("veg_class", "lat", "lon"), fill_value=np.nan, **compression)[:] = np.where(active, output_cv, np.nan)
        variable = target.createVariable("crop_fraction", "f4", ("crop_management", "lat", "lon"), fill_value=np.nan, **compression)
        variable[:] = np.where(active, sensitivity_split, np.nan); variable.class_names = "rainfed|irrigated_non_paddy|irrigated_paddy"
        target.createVariable("synthetic_counterfactual_method", "i1", ("lat", "lon"), **compression)[:] = method
        target.createVariable("nearest_donor_distance_gridcells", "f4", ("lat", "lon"), fill_value=np.nan, **compression)[:] = np.where(nearest, nearest_distance, np.nan)
        target.title = "Synthetic-natural sensitivity for no-MIRCA-support MODIS cropland"
        target.description = (
            "This sensitivity product tests whether results depend on MODIS cropland cells for which MIRCA-OS v2 provides no "
            "rainfed or irrigated management support. It is not an observational reconstruction. Crop is removed only in those "
            "cells and redistributed among VIC natural classes 1-11 and 14 using the same-cell natural composition where available; "
            "otherwise the nearest same-year valid natural composition is used with periodic longitude. Urban class 13 is unchanged. "
            "The product is intended only for sensitivity attribution against the main rainfed-fallback human-impact product."
        )
        target.method_codes = "0 unchanged; 1 local natural composition; 2 nearest natural composition"
        target.year = args.year; target.production_role = "sensitivity only; not the main human-impact parameterization"
    closure = output_cv.sum(axis=0)
    valid = active & (cv.sum(axis=0) > 0.5)
    summary = {
        "year": args.year,
        "removed_crop_mha": float(np.sum(removed[target_mask] * area_ha[target_mask]) / 1e6),
        "local_cells": int(local.sum()), "nearest_cells": int(nearest.sum()),
        "maximum_nearest_distance_gridcells": float(np.max(nearest_distance[nearest])) if np.any(nearest) else 0.0,
        "maximum_cv_closure_error": float(np.max(np.abs(closure[valid] - 1))),
        "maximum_urban_change": float(np.max(np.abs(output_cv[URBAN] - cv[URBAN]))),
        "output": str(args.output.resolve()),
    }
    args.summary.parent.mkdir(parents=True, exist_ok=True)
    args.summary.write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
