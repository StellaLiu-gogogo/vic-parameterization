#!/usr/bin/env python3
"""Audit MODIS-area/MIRCA-composition definition 2 at common snapshot years."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from netCDF4 import Dataset


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--modis-root", type=Path, required=True)
    parser.add_argument("--ratio-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"refusing to overwrite {args.output}")
    records = []
    for year in (2005, 2010, 2015):
        modis_path = args.modis_root / f"MODIS_LC_Type2_cropland_scenarios_{year}_5min_domain_nogl_v2.nc"
        ratio_path = args.ratio_root / f"MIRCA-OS_management_ratios_{year}_5min_domain_nogl.nc"
        with Dataset(modis_path) as modis, Dataset(ratio_path) as ratios:
            if not np.allclose(modis["lat"][:], ratios["lat"][:], rtol=0, atol=1.0e-10) or not np.allclose(modis["lon"][:], ratios["lon"][:], rtol=0, atol=1.0e-10):
                raise ValueError(f"MODIS/MIRCA coordinates differ for {year}")
            crop = np.asarray(modis["crop_raw12"][:], dtype=np.float32)
            area = np.asarray(modis["cell_area"][:], dtype=np.float64)
            active = np.asarray(modis["domain_mask"][:]) > 0
            support = np.asarray(ratios["management_support"][:]) > 0
            ir_fraction = np.ma.filled(ratios["irrigated_fraction"][:], np.nan).astype(np.float32)
            rf_fraction = np.ma.filled(ratios["rainfed_fraction"][:], np.nan).astype(np.float32)
            usable = active & support & np.isfinite(crop)
            irrigated = crop * ir_fraction
            rainfed = crop * rf_fraction
            closure = float(np.max(np.abs(irrigated[usable] + rainfed[usable] - crop[usable])))
            crop_positive = active & (crop > 0)
            unsupported = crop_positive & ~support
            records.append(
                {
                    "year": year,
                    "modis_path": str(modis_path.resolve()),
                    "modis_sha256": sha256(modis_path),
                    "ratio_path": str(ratio_path.resolve()),
                    "ratio_sha256": sha256(ratio_path),
                    "management_supported_active_cells": int(np.sum(active & support)),
                    "modis_crop_positive_cells": int(crop_positive.sum()),
                    "modis_crop_positive_without_mirca_support_cells": int(unsupported.sum()),
                    "modis_crop_area_without_mirca_support_ha": float(np.sum(crop[unsupported] * area[unsupported]) / 1.0e4),
                    "maximum_supported_partition_closure_error": closure,
                    "supported_irrigated_crop_area_ha": float(np.sum(irrigated[usable] * area[usable]) / 1.0e4),
                    "supported_rainfed_crop_area_ha": float(np.sum(rainfed[usable] * area[usable]) / 1.0e4),
                    "supported_modis_crop_area_ha": float(np.sum(crop[usable] * area[usable]) / 1.0e4),
                }
            )
    report = {
        "status": "passed_supported_cells_only",
        "definition": "MODIS LC_Type2 raw12 total area; MIRCA official MMCAG ir/rf composition",
        "unresolved": ["zero-support gap filling", "snapshot temporal mapping", "paddy partition"],
        "records": records,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    partial = args.output.with_suffix(args.output.suffix + ".partial")
    partial.write_text(json.dumps(report, indent=2) + "\n")
    partial.replace(args.output)
    print(f"wrote {args.output}")


if __name__ == "__main__":
    main()
