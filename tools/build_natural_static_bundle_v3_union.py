#!/usr/bin/env python3
"""Build the NAT-S v3 bundle: allocate vegetation tiles on the static ∪ dynamic union.

The v2 bundle allocates tiles from the single static Cv composition. The dynamic
Cv route (NAT-PCV / Gate E5b) fails immediately because lu_force.c terminates
when the Cv forcing is positive for a class that has no allocated tile
(vic/plugins/landuse/src/lu_force.c:80-88). This tool produces v3 from v2 by
adding a tile slot for every (cell, class) where any dynamic year 2003-2022 has
Cv > 0 but the static composition has Cv == 0.

Method (see docs/Natural_bundle_v3_union_tiles_20260822.md):
  1. byte-copy the v2 baseline (md5-verified) so every untouched variable is
     inherited bit-identically;
  2. set Cv = --epsilon (default 1e-6) on the union-only tiles and renormalize
     each active cell to sum to 1 (vic_init.c:1153 allocates only Cv > 0);
  3. recompute Nveg with the v2 rule: count Cv>0 among VIC classes 1-13
     (class 14 bare excluded; vic_init.c:1186-1196 requires
     Nveg <= count(Cv>0) <= Nveg + Nbare with Nbare=1);
  4. LAI/albedo/fcanopy need no new data: the v2 fields carry the full
     2003-2022 static climatology, which is defined on exactly the union
     tiles. The only exceptions are barren-fallback cells never observed by
     MODIS; those get the established barren fallback (LAI=0, fcanopy=floor,
     albedo=0.2). Library and root fields are defined on all active cells for
     every class, so new tiles read real values.
  5. floor fcanopy at --fcanopy-floor (default 1.001e-4): MIN_FCANOPY=1e-4 is
     compared with strict '<' (vic_force.c) and the float32 round-trip of 1e-4
     is 9.9999997e-05, which spams a clamp warning per step/cell/tile.

Only Cv, Nveg, fcanopy and the barren-fallback LAI/albedo entries differ from
v2; the audit tool verifies this exhaustively.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from datetime import date
from pathlib import Path

import netCDF4
import numpy as np

N_CLASSES = 14
BARREN = 13  # zero-based index of VIC class 14


def md5sum(path: Path, chunk: int = 64 * 1024 * 1024) -> str:
    digest = hashlib.md5()
    with open(path, "rb") as handle:
        while True:
            block = handle.read(chunk)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def compute_union_need(dynamic: netCDF4.Dataset, active: np.ndarray) -> np.ndarray:
    """Boolean (class, lat, lon): any dynamic year has Cv > 0 on an active cell."""
    need = np.zeros((N_CLASSES,) + active.shape, dtype=bool)
    for k in range(N_CLASSES):
        dyn = np.ma.filled(dynamic["Cv"][:, k, :, :], 0.0)
        need[k] = active & (dyn > 0.0).any(axis=0)
    return need


def renormalized_cv(cv: np.ndarray, new: np.ndarray,
                    epsilon: float) -> np.ndarray:
    """Insert epsilon on new tiles and renormalize only the cells that gained one.

    Cells without new tiles keep their v2 Cv values bit-identically: their v2
    closure is within 1e-6 of 1 but not exactly 1, so renormalizing them would
    introduce diffs the v3 contract forbids.
    """
    gained = new.any(axis=0)
    out = np.where(new, epsilon, np.nan_to_num(cv, nan=0.0))
    total = out.sum(axis=0)
    with np.errstate(invalid="ignore", divide="ignore"):
        normalized = out / total
    return np.where(gained, normalized, cv)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", required=True, help="v2 bundle to inherit from")
    parser.add_argument("--baseline-md5", default=None,
                        help="expected md5 of the baseline; verified before use")
    parser.add_argument("--dynamic-cv", required=True,
                        help="annual dynamic Cv product defining the union")
    parser.add_argument("--domain", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--sidecar", required=True,
                        help="QA netCDF flagging the added tiles")
    parser.add_argument("--report", required=True, help="build report JSON")
    parser.add_argument("--epsilon", type=float, default=1e-6)
    parser.add_argument("--fcanopy-floor", type=float, default=1.001e-4)
    args = parser.parse_args()

    baseline = Path(args.baseline)
    output = Path(args.output)
    sidecar = Path(args.sidecar)
    if output.exists():
        raise FileExistsError(f"refusing to overwrite {output}")
    if sidecar.exists():
        raise FileExistsError(f"refusing to overwrite {sidecar}")
    output.parent.mkdir(parents=True, exist_ok=True)
    Path(args.report).parent.mkdir(parents=True, exist_ok=True)

    baseline_md5 = md5sum(baseline)
    if args.baseline_md5 and baseline_md5 != args.baseline_md5:
        raise ValueError(
            f"baseline md5 {baseline_md5} != expected {args.baseline_md5}")

    partial = output.with_suffix(output.suffix + ".partial")
    partial.unlink(missing_ok=True)
    shutil.copyfile(baseline, partial)

    report: dict = {
        "baseline": str(baseline),
        "baseline_md5": baseline_md5,
        "dynamic_cv": str(Path(args.dynamic_cv)),
        "domain": str(Path(args.domain)),
        "epsilon": args.epsilon,
        "fcanopy_floor": args.fcanopy_floor,
    }

    with netCDF4.Dataset(args.domain) as dom:
        active = np.ma.filled(dom["mask"][:], 0).astype(int) == 1
        dom_lat = np.asarray(dom["lat"][:], dtype="f8")
        dom_lon = np.asarray(dom["lon"][:], dtype="f8")
    report["active_cells"] = int(active.sum())

    with netCDF4.Dataset(args.dynamic_cv) as dynamic:
        for name, ref in (("lat", dom_lat), ("lon", dom_lon)):
            if not np.allclose(np.asarray(dynamic[name][:], dtype="f8"), ref,
                               rtol=0.0, atol=1e-10):
                raise ValueError(f"dynamic Cv {name} differs from the domain grid")
        need = compute_union_need(dynamic, active)

    try:
        with netCDF4.Dataset(partial, "a") as ds:
            for name, ref in (("lat", dom_lat), ("lon", dom_lon)):
                if not np.allclose(np.asarray(ds[name][:], dtype="f8"), ref,
                                   rtol=0.0, atol=1e-10):
                    raise ValueError(f"baseline {name} differs from the domain grid")

            # --- Cv: add epsilon tiles on need \ have and renormalize -------
            cv_raw = np.ma.filled(ds["Cv"][:], np.nan)
            cv0 = np.nan_to_num(cv_raw, nan=0.0)
            have = (cv0 > 0.0) & active
            bad_closure = active & ~np.isclose(cv0.sum(axis=0), 1.0, atol=1e-6)
            if bad_closure.any():
                raise ValueError(
                    f"baseline Cv closure fails on {int(bad_closure.sum())} cells")
            new = need & ~have
            report["new_tiles_per_class"] = {
                str(k + 1): int(new[k].sum()) for k in range(N_CLASSES)}
            report["new_tiles_total"] = int(new.sum())
            report["cells_with_new_tiles"] = int(new.any(axis=0).sum())
            report["max_new_tiles_per_cell"] = int(new.sum(axis=0).max())

            cv3 = renormalized_cv(cv_raw, new, args.epsilon)
            delta_existing = np.abs(np.where(have, cv3 - cv0, 0.0))
            report["cv_change_on_existing_tiles_max"] = float(delta_existing.max())
            new_vals = cv3[new]
            report["new_tile_cv_min"] = float(new_vals.min()) if new_vals.size else None
            report["new_tile_cv_max"] = float(new_vals.max()) if new_vals.size else None
            gained = new.any(axis=0)
            closure = np.abs(np.where(gained, np.nan_to_num(cv3, nan=0.0).sum(axis=0) - 1.0, 0.0))
            report["cv_closure_max_abs_error_on_gained_cells"] = float(closure.max())
            ds["Cv"][:] = cv3

            # --- Nveg: same rule as v2 (classes 1-13 with Cv > 0) -----------
            nveg_old = np.ma.filled(ds["Nveg"][:], -9999).astype("i4")
            nveg_new = nveg_old.copy()
            nveg_new[active] = np.count_nonzero(
                cv3[:BARREN] > 0.0, axis=0)[active].astype("i4")
            report["nveg_changed_cells"] = int(
                (nveg_new[active] != nveg_old[active]).sum())
            report["nveg_max"] = int(nveg_new[active].max())
            tiles = np.count_nonzero(cv3 > 0.0, axis=0)
            over = int((tiles[active] > nveg_new[active] + 1).sum())
            under = int((tiles[active] < nveg_new[active]).sum())
            if over or under:
                raise ValueError(f"Nveg contract violated: over={over} under={under}")
            ds["Nveg"][:] = nveg_new

            # --- barren-fallback fills for never-observed barren tiles ------
            fallback = {}
            for name, value in (("LAI", 0.0), ("albedo", 0.2),
                                ("fcanopy", args.fcanopy_floor)):
                filled = 0
                cells = np.zeros(active.shape, dtype=bool)
                for month in range(12):
                    plane = np.ma.filled(ds[name][BARREN, month], np.nan)
                    hole = new[BARREN] & ~np.isfinite(plane)
                    if hole.any():
                        plane[hole] = value
                        ds[name][BARREN, month] = plane
                        filled += int(hole.sum())
                        cells |= hole
                fallback[name] = {"values_filled": filled,
                                  "cells": int(cells.sum()), "value": value}
            report["barren_fallback_fill"] = fallback

            # --- verify no non-finite field remains on any new tile ---------
            month_fields = ["LAI", "albedo", "fcanopy", "veg_rough", "displacement"]
            class_fields = ["overstory", "rarc", "rmin", "RGL", "rad_atten",
                            "wind_atten", "trunk_ratio", "wind_h"]
            zone_fields = ["root_depth", "root_fract"]
            nonfinite = {}
            for k in range(N_CLASSES):
                if not new[k].any():
                    continue
                sel = new[k]
                for name in month_fields:
                    n = 0
                    for month in range(12):
                        plane = np.ma.filled(ds[name][k, month], np.nan)
                        n += int((~np.isfinite(plane[sel])).sum())
                    if n:
                        nonfinite[f"{name}[class {k + 1}]"] = n
                for name in zone_fields:
                    n = 0
                    for zone in range(ds.dimensions["root_zone"].size):
                        plane = np.ma.filled(ds[name][k, zone], np.nan)
                        n += int((~np.isfinite(plane[sel])).sum())
                    if n:
                        nonfinite[f"{name}[class {k + 1}]"] = n
                for name in class_fields:
                    plane = np.ma.filled(ds[name][k], np.nan)
                    n = int((~np.isfinite(plane[sel])).sum())
                    if n:
                        nonfinite[f"{name}[class {k + 1}]"] = n
            if nonfinite:
                raise ValueError(f"non-finite fields on new tiles: {nonfinite}")

            # --- fcanopy floor ---------------------------------------------
            floored_values = 0
            fcanopy_min = np.inf
            for k in range(N_CLASSES):
                for month in range(12):
                    plane = np.ma.filled(ds["fcanopy"][k, month], np.nan)
                    finite = np.isfinite(plane)
                    low = finite & (plane < args.fcanopy_floor)
                    if low.any():
                        plane[low] = args.fcanopy_floor
                        ds["fcanopy"][k, month] = plane
                        floored_values += int(low.sum())
                    if finite.any():
                        fcanopy_min = min(fcanopy_min, float(plane[finite].min()))
            report["fcanopy_values_floored"] = floored_values
            report["fcanopy_min_after_floor"] = fcanopy_min

            # --- provenance --------------------------------------------------
            ds.bundle_version = "v3"
            ds.v3_baseline = str(baseline)
            ds.v3_baseline_md5 = baseline_md5
            ds.v3_union_source = str(Path(args.dynamic_cv))
            ds.v3_union_rule = (
                "tile slots allocated on static ∪ dynamic(2003-2022) per-cell "
                "class union; union-only tiles get Cv=epsilon and each active "
                "cell is renormalized to sum to 1; Nveg recomputed as "
                "count(Cv>0 among VIC classes 1-13)")
            ds.v3_epsilon_cv = args.epsilon
            ds.v3_epsilon_rationale = (
                "vic_init.c:1153 allocates tiles only for Cv > 0 strictly; "
                "1e-6 is far below the dynamic product's own cv_gt_0p001 "
                "threshold (1e-3), so it cannot be confused with real cover, "
                "while remaining strictly positive in double precision")
            ds.v3_fcanopy_floor = args.fcanopy_floor
            ds.v3_fcanopy_floor_rationale = (
                "MIN_FCANOPY=1e-4 (vic_def.h:74) is compared with strict < in "
                "vic_force.c; float32(1e-4)=9.9999997e-05 < 1e-4, so 1.001e-4 "
                "is the smallest safe floor after a float32 round-trip")
            ds.v3_new_tile_field_sources = (
                "LAI/albedo/fcanopy inherited unchanged from the v2 fields, "
                "which carry the 2003-2022 static climatology defined on "
                "exactly the union tiles; never-observed barren-fallback "
                "tiles use the established fallback LAI=0, fcanopy=floor, "
                "albedo=0.2; vegetation-library and root fields are defined "
                "on all active cells for every class in v2")
            ds.v3_build_date = date.today().isoformat()
    except Exception:
        partial.unlink(missing_ok=True)
        raise
    partial.rename(output)
    report["output"] = str(output)
    report["output_md5"] = md5sum(output)

    # --- sidecar QA file -----------------------------------------------------
    sidecar_partial = sidecar.with_suffix(sidecar.suffix + ".partial")
    sidecar_partial.unlink(missing_ok=True)
    with netCDF4.Dataset(sidecar_partial, "w", format="NETCDF4") as qa:
        nlat, nlon = active.shape
        for name, size in (("veg_class", N_CLASSES), ("lat", nlat), ("lon", nlon)):
            qa.createDimension(name, size)
        qa.createVariable("veg_class", "i2", ("veg_class",))[:] = np.arange(1, 15)
        qa.createVariable("lat", "f8", ("lat",))[:] = dom_lat
        qa.createVariable("lon", "f8", ("lon",))[:] = dom_lon
        flag = qa.createVariable(
            "union_tile_added", "i1", ("veg_class", "lat", "lon"),
            zlib=True, complevel=4, shuffle=True, fill_value=np.int8(-1))
        arr = np.full(new.shape, -1, dtype="i1")
        arr[:, active] = 0
        arr[new] = 1
        flag[:] = arr
        flag.flag_values = np.array([-1, 0, 1], dtype="i1")
        flag.flag_meanings = "inactive unchanged union_tile_added_in_v3"
        qa.bundle = str(output)
        qa.description = ("tiles added in the NAT-S v3 bundle because dynamic "
                          "Cv 2003-2022 is positive while static Cv is zero")
    sidecar_partial.rename(sidecar)
    report["sidecar"] = str(sidecar)

    with open(args.report, "w") as handle:
        json.dump(report, handle, indent=2, sort_keys=True)
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
