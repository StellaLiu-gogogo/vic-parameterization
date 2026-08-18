#!/usr/bin/env python3
"""Create new dynamic/static VIC14 Cv products with explicit bare fallback."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from uuid import uuid4

import netCDF4
import numpy as np

from vic_parameter.cv_fallback import apply_barren_fallback, assert_active_closure


def _read(var, key):
    return np.ma.asarray(var[key]).astype(np.float32).filled(np.nan)


def _copy_attrs(source, target, *, skip=()):
    for name in source.ncattrs():
        if name not in skip:
            target.setncattr(name, source.getncattr(name))


def _create_like(source: netCDF4.Dataset, path: Path):
    tmp = path.with_name(f".{path.name}.{uuid4().hex}.tmp.nc")
    path.parent.mkdir(parents=True, exist_ok=True)
    root = netCDF4.Dataset(tmp, "w", format="NETCDF4")
    for name, dim in source.dimensions.items():
        root.createDimension(name, None if dim.isunlimited() else len(dim))
    _copy_attrs(source, root)
    for name, src in source.variables.items():
        if name == "Cv":
            continue
        fill = getattr(src, "_FillValue", None)
        kwargs = {"fill_value": fill} if fill is not None else {}
        dst = root.createVariable(name, src.dtype, src.dimensions, **kwargs)
        _copy_attrs(src, dst, skip=("_FillValue",))
        dst[:] = src[:]
    cvsrc = source["Cv"]
    cv = root.createVariable(
        "Cv", "f4", cvsrc.dimensions, fill_value=np.nan, zlib=True,
        complevel=4, shuffle=True, fletcher32=True,
        chunksizes=tuple(cvsrc.chunking()),
    )
    _copy_attrs(cvsrc, cv, skip=("_FillValue",))
    flag_dims = tuple(d for d in cvsrc.dimensions if d != "veg_class")
    chunk = tuple(1 if d == "year" else min(120 if d == "lat" else 480, len(source.dimensions[d])) for d in flag_dims)
    flag = root.createVariable(
        "cv_barren_fallback_flag", "u1", flag_dims, fill_value=np.uint8(255),
        zlib=True, complevel=4, shuffle=True, chunksizes=chunk,
    )
    flag.flag_values = np.array([0, 1], dtype=np.uint8)
    flag.flag_meanings = "observed_terrestrial_composition barren_fallback_no_terrestrial_Cv"
    return tmp, root, cv, flag


def _process(source_path: Path, output_path: Path, active: np.ndarray, tolerance: float):
    if output_path.exists():
        raise FileExistsError(f"refusing to overwrite {output_path}")
    reports = []
    tmp = root = None
    try:
        with netCDF4.Dataset(source_path) as source:
            tmp, root, cvout, flagout = _create_like(source, output_path)
            years = range(len(source.dimensions["year"])) if "year" in source.dimensions else [None]
            for index in years:
                raw = _read(source["Cv"], index if index is not None else slice(None))
                fixed, fallback = apply_barren_fallback(raw, active, bare_index=13)
                error = assert_active_closure(fixed, active, tolerance)
                if index is None:
                    cvout[:] = fixed
                    flagout[:] = np.where(active, fallback.astype(np.uint8), np.uint8(255))
                else:
                    cvout[index] = fixed
                    flagout[index] = np.where(active, fallback.astype(np.uint8), np.uint8(255))
                reports.append({
                    "year": int(source["year"][index]) if index is not None else None,
                    "fallback_cells": int(fallback.sum()),
                    "maximum_active_closure_error": error,
                })
                root.sync()
            root.product_status = "approved canonical-domain Cv with explicit class-14 barren fallback"
            root.canonical_domain_contract = "every active cell has finite nonnegative Cv summing to one"
            root.barren_fallback_rule = (
                "if an active cell has no finite positive terrestrial Cv composition, "
                "set VIC class 14 barren Cv=1 and all other classes=0"
            )
            root.barren_fallback_scientific_scope = (
                "numerical compatibility for canonical active cells classified as open water by MODIS; "
                "does not represent an observed barren surface or explicit lake physics"
            )
            root.close(); root = None
        os.replace(tmp, output_path)
        return reports
    except BaseException:
        if root is not None:
            root.close()
        if tmp is not None:
            Path(tmp).unlink(missing_ok=True)
        raise


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--dynamic", type=Path, required=True)
    p.add_argument("--static", type=Path, required=True)
    p.add_argument("--domain", type=Path, required=True)
    p.add_argument("--dynamic-output", type=Path, required=True)
    p.add_argument("--static-output", type=Path, required=True)
    p.add_argument("--manifest", type=Path, required=True)
    p.add_argument("--tolerance", type=float, default=1e-6)
    args = p.parse_args()
    if args.manifest.exists():
        raise FileExistsError(f"refusing to overwrite {args.manifest}")
    with netCDF4.Dataset(args.domain) as domain:
        active = _read(domain["mask"], slice(None)) > 0
    dynamic = _process(args.dynamic, args.dynamic_output, active, args.tolerance)
    static = _process(args.static, args.static_output, active, args.tolerance)
    report = {
        "schema_version": 1,
        "status": "passed_canonical_domain_closure",
        "domain_active_cells": int(active.sum()),
        "fallback_class": 14,
        "fallback_name": "barren",
        "dynamic": dynamic,
        "static": static[0],
        "dynamic_output": str(args.dynamic_output.resolve()),
        "static_output": str(args.static_output.resolve()),
    }
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    tmp = args.manifest.with_name(f".{args.manifest.name}.{uuid4().hex}.tmp")
    tmp.write_text(json.dumps(report, indent=2) + "\n")
    os.replace(tmp, args.manifest)


if __name__ == "__main__":
    main()
