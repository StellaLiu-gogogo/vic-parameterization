#!/usr/bin/env python3
"""Audit or fill global LAI/NDVI/fcanopy against an explicit Cv mask."""

from __future__ import annotations

import argparse
import json
import os
from collections import Counter
from pathlib import Path
from uuid import uuid4

import netCDF4
import numpy as np

from vic_parameter.vegetation_gapfill import (
    FLAG_MEANINGS,
    FLAG_ORIGINAL,
    FLAG_USABLE_FALLBACK,
    fill_class_month,
    neighbour_same_class_mean,
    valid_physical,
)
from vic_parameter.landcover import LCTYPE2_TO_VIC14

PRODUCTS = {
    "lai": ((0.0, 10.0), 0.0),
    "ndvi": ((-1.0, 1.0), None),
    "fcanopy": ((0.0, 1.0), 0.0),
}

def _read(variable, key) -> np.ndarray:
    return np.asarray(np.ma.filled(variable[key], np.nan), dtype="float32")


def _copy_coordinate(src, dst, name: str) -> None:
    sv = src[name]
    dv = dst.createVariable(name, sv.dtype, sv.dimensions)
    dv[:] = sv[:]
    for attr in sv.ncattrs():
        if attr != "_FillValue":
            dv.setncattr(attr, sv.getncattr(attr))


def _active_union(cv, class_index: int, threshold: float) -> np.ndarray:
    result = np.zeros((len(cv.dimensions["lat"]), len(cv.dimensions["lon"])), bool)
    for year in range(len(cv.dimensions["year"])):
        values = _read(cv["Cv"], (year, class_index))
        result |= np.isfinite(values) & (values > threshold)
    return result


def _tier_observation(dynamic, product: str, time_index: int, raw_indices, tier: str):
    """Support-weight one or more raw LC_Type2 classes for one QA tier."""
    numerator = denominator = None
    for raw_index in raw_indices:
        value = _read(dynamic[f"{product}_{tier}"], (time_index, raw_index))
        support = _read(dynamic[f"weighted_subcell_days_{tier}"], (time_index, raw_index))
        good = np.isfinite(value) & np.isfinite(support) & (support > 0)
        if numerator is None:
            numerator = np.zeros(value.shape, dtype="float64")
            denominator = np.zeros(value.shape, dtype="float64")
        numerator += np.where(good, value * support, 0.0)
        denominator += np.where(good, support, 0.0)
    result = np.full(numerator.shape, np.nan, dtype="float32")
    np.divide(numerator, denominator, out=result, where=denominator > 0)
    return result, denominator.astype("float32")


def _hybrid_observation(dynamic, product: str, time_index: int, raw_indices) -> tuple[np.ndarray, np.ndarray]:
    """Use strict where valid and usable only where strict is unavailable."""
    strict, _ = _tier_observation(dynamic, product, time_index, raw_indices, "strict")
    usable, _ = _tier_observation(dynamic, product, time_index, raw_indices, "usable")
    strict_good = np.isfinite(strict)
    fallback = ~strict_good & np.isfinite(usable)
    return np.where(strict_good, strict, usable).astype("float32"), fallback


def _hybrid_climatology(dynamic, product: str, month_index: int, raw_indices):
    """Build the exact support-weighted hybrid same-cell monthly climatology."""
    numerator = np.zeros(
        (len(dynamic.dimensions["lat"]), len(dynamic.dimensions["lon"])),
        dtype="float64",
    )
    denominator = np.zeros_like(numerator)
    for time_index in range(month_index, 240, 12):
        strict, strict_support = _tier_observation(
            dynamic, product, time_index, raw_indices, "strict"
        )
        usable, usable_support = _tier_observation(
            dynamic, product, time_index, raw_indices, "usable"
        )
        choose_strict = np.isfinite(strict) & (strict_support > 0)
        choose_usable = (
            ~choose_strict & np.isfinite(usable)
        )
        values = np.where(choose_strict, strict, usable)
        support = np.where(choose_strict, strict_support, usable_support)
        chosen = choose_strict | choose_usable
        numerator += np.where(chosen, values * support, 0.0)
        denominator += np.where(chosen, support, 0.0)
    result = np.full(numerator.shape, np.nan, dtype="float32")
    np.divide(numerator, denominator, out=result, where=denominator > 0)
    return result


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--dynamic", type=Path, required=True)
    p.add_argument("--static", type=Path, required=True)
    p.add_argument("--dynamic-cv", type=Path, required=True)
    p.add_argument("--product", choices=PRODUCTS, required=True)
    p.add_argument("--tier", choices=("strict", "usable", "hybrid"), required=True)
    p.add_argument("--cv-threshold", type=float, required=True)
    p.add_argument("--output", type=Path)
    p.add_argument("--manifest", type=Path, required=True)
    p.add_argument("--audit-only", action="store_true")
    p.add_argument("--approved-final", action="store_true",
                   help="mark output as using project-approved tier and Cv threshold")
    args = p.parse_args()
    if args.cv_threshold < 0:
        raise ValueError("--cv-threshold must be nonnegative")
    if args.audit_only == (args.output is not None):
        raise ValueError("choose exactly one of --audit-only or --output")
    if args.manifest.exists() or (args.output and args.output.exists()):
        raise FileExistsError("refusing to overwrite output or manifest")

    limits, bare_value = PRODUCTS[args.product]
    variable = f"{args.product}_{args.tier}"
    counts: Counter[int] = Counter()
    active_counts: Counter[int] = Counter()
    out_of_range = 0
    unresolved = 0
    tmp = None
    dst = None
    try:
        with (
            netCDF4.Dataset(args.dynamic) as dynamic,
            netCDF4.Dataset(args.static) as static,
            netCDF4.Dataset(args.dynamic_cv) as cv,
        ):
            if args.tier == "hybrid":
                required = (
                    f"{args.product}_strict", f"{args.product}_usable",
                    "weighted_subcell_days_strict", "weighted_subcell_days_usable",
                )
                missing = [name for name in required if name not in dynamic.variables]
                if missing:
                    raise KeyError(f"hybrid inputs missing: {missing}")
            elif variable not in dynamic.variables or variable not in static.variables:
                raise KeyError(variable)
            for dim, expected in (("veg_class", 16), ("time", 240), ("month", 12)):
                source = static if dim == "month" else dynamic
                if len(source.dimensions[dim]) != expected:
                    raise ValueError(f"unexpected {dim} length")
            for source in (static, cv):
                if not np.array_equal(dynamic["lat"][:], source["lat"][:]):
                    raise ValueError("latitude mismatch")
                if not np.array_equal(dynamic["lon"][:], source["lon"][:]):
                    raise ValueError("longitude mismatch")
            if len(cv.dimensions["veg_class"]) != 14:
                raise ValueError("corrected Cv must contain 14 VIC classes")
            if args.output:
                args.output.parent.mkdir(parents=True, exist_ok=True)
                tmp = args.output.with_name(f".{args.output.name}.{uuid4().hex}.tmp.nc")
                dst = netCDF4.Dataset(tmp, "w", format="NETCDF4")
                for name, dim in dynamic.dimensions.items():
                    dst.createDimension(name, 14 if name == "veg_class" else len(dim))
                for name in ("time", "lat", "lon"):
                    _copy_coordinate(dynamic, dst, name)
                vc = dst.createVariable("veg_class", "i2", ("veg_class",))
                vc[:] = np.arange(1, 15, dtype="int16")
                vc.source_mapping = "Dropper VIC-14 mapping from MCD12Q1 LC_Type2"
                shape_variable = (
                    f"{args.product}_strict" if args.tier == "hybrid" else variable
                )
                shape = dynamic[shape_variable].shape
                chunks = (1, 1, min(120, shape[2]), min(240, shape[3]))
                out = dst.createVariable(
                    args.product, "f4", dynamic[shape_variable].dimensions,
                    fill_value=np.nan, zlib=True, complevel=4, shuffle=True,
                    fletcher32=True, chunksizes=chunks,
                )
                flag = dst.createVariable(
                    "gapfill_flag", "u1", dynamic[shape_variable].dimensions,
                    fill_value=np.uint8(255), zlib=True, complevel=4,
                    shuffle=True, fletcher32=True, chunksizes=chunks,
                )
                flag.flag_values = np.array(sorted(FLAG_MEANINGS), dtype="uint8")
                flag.flag_meanings = " ".join(
                    FLAG_MEANINGS[key] for key in sorted(FLAG_MEANINGS)
                )

            for class_index, raw_indices in enumerate(LCTYPE2_TO_VIC14):
                active = _active_union(cv, class_index, args.cv_threshold)
                active_counts[class_index + 1] = int(active.sum())
                for month_index in range(12):
                    climate = (
                        _hybrid_climatology(
                            dynamic, args.product, month_index, raw_indices
                        )
                        if args.tier == "hybrid"
                        else _read(static[variable], (month_index, class_index))
                    )
                    climate_valid = np.where(
                        valid_physical(climate, limits), climate, np.nan
                    )
                    neighbour = neighbour_same_class_mean(climate_valid, active)
                    reference = climate[active & valid_physical(climate, limits)]
                    global_reference = (
                        float(np.median(reference)) if reference.size else None
                    )
                    for time_index in range(month_index, 240, 12):
                        if args.tier == "hybrid":
                            observed, usable_fallback = _hybrid_observation(
                                dynamic, args.product, time_index, raw_indices
                            )
                        else:
                            observed = _read(dynamic[variable], (time_index, class_index))
                            usable_fallback = np.zeros(observed.shape, dtype=bool)
                        out_of_range += int(
                            (
                                np.isfinite(observed)
                                & ~valid_physical(observed, limits)
                                & active
                            ).sum()
                        )
                        filled, flags = fill_class_month(
                            observed, climate, active, limits=limits,
                            bare_value=bare_value if class_index == 13 else None,
                            neighbour_reference=neighbour,
                            global_reference=global_reference,
                        )
                        flags[
                            usable_fallback & (flags == FLAG_ORIGINAL)
                        ] = FLAG_USABLE_FALLBACK
                        values, frequencies = np.unique(
                            flags[active], return_counts=True
                        )
                        counts.update(
                            {
                                int(value): int(number)
                                for value, number in zip(values, frequencies)
                            }
                        )
                        unresolved += int((flags[active] == 5).sum())
                        if dst is not None:
                            out[time_index, class_index] = filled
                            flag[time_index, class_index] = flags
                if dst is not None:
                    dst.sync()
            if dst is not None:
                dst.product = args.product
                dst.qa_tier = args.tier
                if args.tier == "hybrid":
                    dst.qa_tier_rule = (
                        "strict observation first; usable observation only when strict is missing"
                    )
                dst.cv_mask = "union of annual Cv strictly above explicit threshold"
                dst.cv_threshold = args.cv_threshold
                dst.class_mapping = (
                    "LC_Type2 water excluded; raw 1-11 -> VIC 1-11; "
                    "raw 12+14 -> VIC 12; raw 13 -> VIC 13; raw 15 -> VIC 14"
                )
                if args.approved_final:
                    dst.product_status = "final approved vegetation-history product"
                else:
                    dst.candidate_status = (
                        "not a final VIC product until Cv threshold and QA tier are approved"
                    )
                dst.close()
                dst = None
                os.replace(tmp, args.output)

        report = {
            "status": (
                "audit_only" if args.audit_only else
                "final_approved_dynamic_product" if args.approved_final else
                "candidate_gapfilled_product"
            ),
            "product": args.product,
            "tier": args.tier,
            "physical_limits": limits,
            "dynamic_source": str(args.dynamic.resolve()),
            "cv_mask_source": str(args.dynamic_cv.resolve()),
            "cv_mask_rule": f"annual union; Cv > {args.cv_threshold}",
            "decision_status": (
                "approved: strict-first/usable-fallback and Cv > 0.001"
                if args.approved_final else
                "Cv threshold or QA tier is not yet a final project decision"
            ),
            "active_cells_by_class": dict(active_counts),
            "flag_counts": {
                FLAG_MEANINGS[key]: counts.get(key, 0) for key in sorted(FLAG_MEANINGS)
            },
            "original_out_of_physical_range": out_of_range,
            "unresolved_active_values": unresolved,
        }
        args.manifest.parent.mkdir(parents=True, exist_ok=True)
        manifest_tmp = args.manifest.with_name(
            f".{args.manifest.name}.{uuid4().hex}.tmp"
        )
        manifest_tmp.write_text(json.dumps(report, indent=2) + "\n")
        os.replace(manifest_tmp, args.manifest)
    except BaseException:
        if dst is not None:
            dst.close()
        if tmp is not None:
            Path(tmp).unlink(missing_ok=True)
        raise


if __name__ == "__main__":
    main()
