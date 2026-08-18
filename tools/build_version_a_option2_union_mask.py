#!/usr/bin/env python3
"""Extend the Version A activity union for Option 2 seasonal barren tiles."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path

import netCDF4
import numpy as np

from vic_parameter.human_impact.monthly_landuse import snapshot_bracket


BARREN_BIT = np.uint16(1 << 15)
CROP_INDICES = (11, 13, 14)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def seasonal_fallow_support(
    crop_envelope: np.ndarray,
    lower_rf: np.ndarray,
    lower_ir: np.ndarray,
    upper_rf: np.ndarray,
    upper_ir: np.ndarray,
    weight: float,
) -> np.ndarray:
    """Return cells where Option 2 produces positive fallow in any month."""
    crop = np.asarray(crop_envelope, dtype=np.float64)
    rf = (1.0 - weight) * np.asarray(lower_rf) + weight * np.asarray(upper_rf)
    irrigated = (1.0 - weight) * np.asarray(lower_ir) + weight * np.asarray(upper_ir)
    simultaneous = rf + irrigated
    peak = np.max(simultaneous, axis=0)
    minimum = np.min(simultaneous, axis=0)
    return np.isfinite(crop) & (crop > 0) & (peak > 0) & (minimum < peak)


def copy_variable(source, target, name: str) -> None:
    src = source[name]
    fill = src.getncattr("_FillValue") if "_FillValue" in src.ncattrs() else None
    options = {"fill_value": fill} if fill is not None else {}
    filters = src.filters()
    for key in ("zlib", "complevel", "shuffle", "fletcher32"):
        if filters.get(key) is not None:
            options[key] = filters[key]
    chunking = src.chunking()
    if isinstance(chunking, list):
        options["chunksizes"] = tuple(chunking)
    dst = target.createVariable(name, src.dtype, src.dimensions, **options)
    dst.setncatts({key: src.getncattr(key) for key in src.ncattrs() if key != "_FillValue"})
    dst[:] = src[:]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-mask", type=Path, required=True)
    parser.add_argument("--annual-root", type=Path, required=True)
    parser.add_argument("--snapshot-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--start-year", type=int, default=2003)
    parser.add_argument("--end-year", type=int, default=2022)
    parser.add_argument("--row-block", type=int, default=60)
    args = parser.parse_args()
    partial = args.output.with_suffix(args.output.suffix + ".partial")
    if args.output.exists() or args.manifest.exists() or partial.exists():
        raise FileExistsError("refusing to overwrite Option 2 union-mask product")
    if args.start_year > args.end_year:
        raise ValueError("start-year must not exceed end-year")

    annual_pattern = "coverage_VersionA_v5_{}.nc"
    snapshot_pattern = "MIRCA-OS_v2_management_diagnostics_{}_5min_domain_exact.nc"
    args.output.parent.mkdir(parents=True, exist_ok=True)
    yearly_counts: dict[str, int] = {}
    try:
        with netCDF4.Dataset(args.base_mask) as base:
            nlat, nlon = len(base.dimensions["lat"]), len(base.dimensions["lon"])
            original_bits = np.asarray(base["class_union_bits"][:], dtype=np.uint16)
            option2_union = np.zeros((nlat, nlon), dtype=bool)
            years = list(range(args.start_year, args.end_year + 1))
            yearly_counts = {str(year): 0 for year in years}
            annuals = {
                year: netCDF4.Dataset(args.annual_root / annual_pattern.format(year))
                for year in years
            }
            snapshot_years = sorted({anchor for year in years for anchor in snapshot_bracket(year)[:2]})
            snapshots = {
                year: netCDF4.Dataset(args.snapshot_root / snapshot_pattern.format(year))
                for year in snapshot_years
            }
            try:
                for start in range(0, nlat, args.row_block):
                    rows = slice(start, min(start + args.row_block, nlat))
                    monthly = {
                        year: {
                            name: np.asarray(source[name][:, rows, :])
                            for name in ("monthly_rf", "monthly_ir")
                        }
                        for year, source in snapshots.items()
                    }
                    for year, annual in annuals.items():
                        lower_year, upper_year, weight, _ = snapshot_bracket(year)
                        cv = np.ma.filled(annual["coverage"][0, CROP_INDICES, rows, :], np.nan)
                        crop = np.sum(cv, axis=0)
                        support = seasonal_fallow_support(
                            crop,
                            monthly[lower_year]["monthly_rf"], monthly[lower_year]["monthly_ir"],
                            monthly[upper_year]["monthly_rf"], monthly[upper_year]["monthly_ir"],
                            weight,
                        )
                        option2_union[rows] |= support
                        yearly_counts[str(year)] += int(support.sum())
            finally:
                for source in [*annuals.values(), *snapshots.values()]:
                    source.close()

            extended_bits = original_bits | np.where(option2_union, BARREN_BIT, np.uint16(0))
            newly_allocated = option2_union & ((original_bits & BARREN_BIT) == 0)
            with netCDF4.Dataset(partial, "w", format="NETCDF4") as target:
                for name, dimension in base.dimensions.items():
                    target.createDimension(name, None if dimension.isunlimited() else len(dimension))
                for name in base.variables:
                    copy_variable(base, target, name)
                target["class_union_bits"][:] = extended_bits
                added = target.createVariable(
                    "option2_class16_added", "u1", ("lat", "lon"), zlib=True,
                    complevel=4, shuffle=True,
                )
                added[:] = newly_allocated
                added.long_name = "class 16 newly added for 2003-2022 Option 2 seasonal fallow union"
                target.setncatts({key: base.getncattr(key) for key in base.ncattrs()})
                target.option2_union_rule = (
                    "annual crop envelope > 0 and interpolated MIRCA monthly simultaneous "
                    "growing area has positive seasonal range in any year 2003-2022"
                )
                target.option2_union_base = str(args.base_mask.resolve())
        os.replace(partial, args.output)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise

    payload = {
        "schema_version": 1,
        "status": "pass",
        "years": [args.start_year, args.end_year],
        "yearly_fallow_support_cells": yearly_counts,
        "option2_union_cells": int(option2_union.sum()),
        "existing_class16_cells_in_option2_union": int((option2_union & ~newly_allocated).sum()),
        "newly_allocated_class16_cells": int(newly_allocated.sum()),
        "base_mask": {"path": str(args.base_mask.resolve()), "sha256": sha256(args.base_mask)},
        "output": {"path": str(args.output.resolve()), "sha256": sha256(args.output)},
    }
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    args.manifest.write_text(json.dumps(payload, indent=2) + "\n")
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
