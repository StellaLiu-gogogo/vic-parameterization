#!/usr/bin/env python3
"""Build three-way MIRCA-OS v2 management-composition snapshots."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from netCDF4 import Dataset


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ratio-root", type=Path, required=True)
    parser.add_argument("--paddy-root", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args()
    report = {"definition": "MMCAG-constrained three-way composition", "years": []}
    for year in (2000, 2005, 2010, 2015, 2020):
        ratio_path = args.ratio_root / f"MIRCA-OS_management_ratios_{year}_5min_domain_nogl.nc"
        paddy_path = args.paddy_root / f"MIRCA-OS_v2_paddy_partition_{year}_5min_domain_nogl.nc"
        with Dataset(ratio_path) as source:
            lat = np.asarray(source["lat"][:])
            lon = np.asarray(source["lon"][:])
            ir = np.asarray(source["mirca_max_ir_ha"][:], dtype=np.float32)
            rf = np.asarray(source["mirca_max_rf_ha"][:], dtype=np.float32)
        with Dataset(paddy_path) as source:
            raw_paddy = np.asarray(source["max_monthly_paddy_ha"][:], dtype=np.float32)
        paddy = np.minimum(raw_paddy, ir)
        nonpaddy = ir - paddy
        total = ir.astype(np.float64) + rf.astype(np.float64)
        support = total > 0
        fractions = []
        for area in (rf, nonpaddy, paddy):
            fraction = np.full(ir.shape, np.nan, dtype=np.float32)
            np.divide(area, total, out=fraction, where=support)
            fractions.append(fraction)
        output = args.output_root / f"MIRCA-OS_v2_crop_split_ratios_{year}_5min_domain_nogl.nc"
        if output.exists():
            raise FileExistsError(f"refusing to overwrite {output}")
        output.parent.mkdir(parents=True, exist_ok=True)
        with Dataset(output, "w", format="NETCDF4") as target:
            target.createDimension("crop_management", 3)
            target.createDimension("lat", lat.size)
            target.createDimension("lon", lon.size)
            target.createVariable("crop_management", "i1", ("crop_management",))[:] = (1, 2, 3)
            target.createVariable("lat", "f8", ("lat",))[:] = lat
            target.createVariable("lon", "f8", ("lon",))[:] = lon
            compression = {"zlib": True, "complevel": 4, "shuffle": True, "fletcher32": True}
            variable = target.createVariable("management_fraction", "f4", ("crop_management", "lat", "lon"), fill_value=np.nan, **compression)
            variable[:] = np.stack(fractions)
            variable.class_names = "rainfed|irrigated_non_paddy|irrigated_paddy"
            target.createVariable("management_support", "i1", ("lat", "lon"), **compression)[:] = support
            target.createVariable("raw_paddy_ha", "f4", ("lat", "lon"), **compression)[:] = raw_paddy
            target.createVariable("constrained_paddy_ha", "f4", ("lat", "lon"), **compression)[:] = paddy
            target.createVariable("paddy_clipped_ha", "f4", ("lat", "lon"), **compression)[:] = raw_paddy - paddy
            target.year = year
            target.definition = "rainfed=rf; irrigated_paddy=min(raw_paddy,max_ir); irrigated_non_paddy=max_ir-irrigated_paddy; normalize by max_ir+max_rf"
            target.zero_support_policy = "fractions remain missing"
        closure = np.nansum(np.stack(fractions), axis=0)
        report["years"].append({
            "year": year,
            "support_cells": int(support.sum()),
            "paddy_clipped_mha": float((raw_paddy - paddy).sum() / 1e6),
            "maximum_supported_fraction_closure_error": float(np.max(np.abs(closure[support] - 1))),
            "output": str(output.resolve()),
        })
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    args.manifest.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
