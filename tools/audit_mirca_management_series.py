#!/usr/bin/env python3
"""Audit MIRCA management diagnostics against distributed MMCAG GeoTIFFs."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import rasterio
from netCDF4 import Dataset


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--product-root", type=Path, required=True)
    parser.add_argument("--mirca-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"refusing to overwrite {args.output}")
    records = []
    for year in (2000, 2005, 2010, 2015):
        product = args.product_root / f"MIRCA-OS_management_diagnostics_{year}_5min_domain_nogl.nc"
        if not product.is_file():
            raise FileNotFoundError(product)
        with Dataset(product) as dataset:
            lat = np.asarray(dataset["lat"][:])
            lon = np.asarray(dataset["lon"][:])
            if not (np.all(np.diff(lat) > 0) and np.all(np.diff(lon) > 0)):
                raise ValueError(f"non-VIC coordinate order in {product}")
            monthly_ir = np.asarray(dataset["monthly_ir"][:], dtype=np.float32)
            monthly_rf = np.asarray(dataset["monthly_rf"][:], dtype=np.float32)
            monthly_paddy = np.asarray(dataset["monthly_paddy"][:], dtype=np.float32)
            if np.any(monthly_paddy > monthly_ir + 1.0e-4):
                raise ValueError(f"paddy exceeds irrigated area in {product}")
            expected = {
                "ir": np.max(monthly_ir, axis=0),
                "rf": np.max(monthly_rf, axis=0),
            }
            closure = float(
                np.max(
                    np.abs(
                        np.asarray(dataset["max_simultaneous_total"][:])
                        - np.max(monthly_ir + monthly_rf, axis=0)
                    )
                )
            )
            comparisons = {}
            for system in ("ir", "rf"):
                official = (
                    args.mirca_root
                    / "Maximum_Monthly_Cropped_Area_Grids"
                    / str(year)
                    / "5-arcminute"
                    / f"MIRCA-OS_{year}_{system}.tif"
                )
                with rasterio.open(official) as raster:
                    source = raster.read(1).astype(np.float32)
                    source_lat = np.array([raster.xy(row, 0)[1] for row in range(raster.height)])
                    selected = (source_lat >= lat.min() - 1.0e-10) & (source_lat <= lat.max() + 1.0e-10)
                    reference = source[selected][::-1]
                difference = expected[system] - reference
                comparisons[system] = {
                    "official_path": str(official.resolve()),
                    "maximum_absolute_difference_ha": float(np.nanmax(np.abs(difference))),
                    "mean_absolute_difference_ha": float(np.nanmean(np.abs(difference))),
                    "different_cells_gt_1e-3_ha": int(np.sum(np.abs(difference) > 1.0e-3)),
                }
            records.append(
                {
                    "year": year,
                    "path": str(product.resolve()),
                    "bytes": product.stat().st_size,
                    "sha256": sha256(product),
                    "simultaneous_total_closure_error_ha": closure,
                    "official_mmcag_comparison": comparisons,
                }
            )
    maximum_official_difference = max(
        comparison["maximum_absolute_difference_ha"]
        for record in records
        for comparison in record["official_mmcag_comparison"].values()
    )
    report = {
        "status": "passed" if maximum_official_difference <= 1.0e-3 else "rejected",
        "acceptance_threshold_maximum_absolute_difference_ha": 1.0e-3,
        "maximum_official_difference_ha": maximum_official_difference,
        "records": records,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    partial = args.output.with_suffix(args.output.suffix + ".partial")
    partial.write_text(json.dumps(report, indent=2) + "\n")
    partial.replace(args.output)
    print(f"audited {len(records)} MIRCA years; wrote {args.output}")


if __name__ == "__main__":
    main()
