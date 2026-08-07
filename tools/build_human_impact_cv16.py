#!/usr/bin/env python3
"""Assemble a 16-class human-impact Cv interface with bare soil last."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from netCDF4 import Dataset


CLASS_NAMES = (
    "evergreen_needleleaf", "evergreen_broadleaf", "deciduous_needleleaf",
    "deciduous_broadleaf", "mixed_forest", "closed_shrubland", "open_shrubland",
    "woody_savanna", "savanna", "grassland", "permanent_wetland", "rainfed_crop",
    "urban", "irrigated_non_paddy_crop", "irrigated_paddy_crop", "barren",
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--year", type=int, required=True)
    parser.add_argument("--candidate-root", type=Path, required=True)
    parser.add_argument("--split-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--summary", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists() or args.summary.exists():
        raise FileExistsError("refusing to overwrite Cv16 interface")
    candidate_path = args.candidate_root / f"MODIS_MIRCA_v2_candidate_L_{args.year}_VIC14_domain_nogl.nc"
    split_path = args.split_root / f"MIRCA-OS_v2_candidate_L_crop_split_{args.year}_5min_domain_nogl.nc"
    with Dataset(candidate_path) as source:
        lat = np.asarray(source["lat"][:]); lon = np.asarray(source["lon"][:])
        old = np.ma.filled(source["Cv"][:], np.nan).astype(np.float32)
    with Dataset(split_path) as source:
        crop = np.ma.filled(source["crop_fraction"][:], np.nan).astype(np.float32)
    cv = np.full((16,) + old.shape[1:], np.nan, dtype=np.float32)
    cv[:11] = old[:11]
    cv[11] = crop[0]
    cv[12] = old[12]
    cv[13] = crop[1]
    cv[14] = crop[2]
    cv[15] = old[13]
    valid = np.isfinite(old).any(axis=0)
    nveg = np.sum(np.nan_to_num(cv[:15], nan=0) > 0, axis=0).astype(np.int16)
    closure = np.nansum(cv, axis=0)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with Dataset(args.output, "w", format="NETCDF4") as target:
        target.createDimension("veg_class", 16); target.createDimension("lat", lat.size); target.createDimension("lon", lon.size)
        ids = target.createVariable("veg_class", "i2", ("veg_class",)); ids[:] = np.arange(1, 17); ids.class_names = "|".join(CLASS_NAMES)
        target.createVariable("lat", "f8", ("lat",))[:] = lat; target.createVariable("lon", "f8", ("lon",))[:] = lon
        compression = {"zlib": True, "complevel": 4, "shuffle": True, "fletcher32": True}
        target.createVariable("Cv", "f4", ("veg_class", "lat", "lon"), fill_value=np.nan, **compression)[:] = cv
        target.createVariable("Nveg", "i2", ("lat", "lon"), fill_value=-1, **compression)[:] = np.where(valid, nveg, -1)
        target.title = "Human-impact Version A 16-class Cv interface"
        target.class_contract = "1-11 natural unchanged; 12 rainfed crop; 13 urban; 14 irrigated non-paddy; 15 irrigated paddy; 16 barren"
        target.bare_soil_contract = "class 16 is last because VIC assumes the final Nbare class is bare soil"
        target.irrigation_contract = "irrigation veg_class=[14,15], paddy=[0,1]; class 12 is not an irrigation class"
        target.product_status = "Cv/Nveg interface only; NOT a runnable VIC parameter bundle"
        target.missing_bundle_components = "root_depth|root_fract|LAI|fcanopy|albedo|roughness|displacement|vegetation_library|soil|snowbands"
        target.year = args.year; target.candidate_source = str(candidate_path.resolve()); target.crop_split_source = str(split_path.resolve())
    summary = {
        "year": args.year, "output": str(args.output.resolve()),
        "maximum_cv_closure_error": float(np.max(np.abs(closure[valid] - 1))),
        "maximum_nveg": int(np.max(nveg[valid])), "minimum_nveg": int(np.min(nveg[valid])),
        "cells_with_rainfed": int(np.sum(np.nan_to_num(cv[11]) > 0)),
        "cells_with_irrigated_non_paddy": int(np.sum(np.nan_to_num(cv[13]) > 0)),
        "cells_with_irrigated_paddy": int(np.sum(np.nan_to_num(cv[14]) > 0)),
    }
    args.summary.parent.mkdir(parents=True, exist_ok=True); args.summary.write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
