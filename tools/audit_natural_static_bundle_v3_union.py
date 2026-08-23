#!/usr/bin/env python3
"""Acceptance audit for a NAT-S v3 union-tile bundle against its v2 baseline.

Produces the evidence required by the v3 acceptance criteria:
  1. dynamic-Cv compatibility: for every year 2003-2022, zero active cells
     where dynamic Cv > 0 while the bundle Cv == 0 (the lu_force.c criterion);
  2. no regression: every variable outside the sanctioned set (Cv, Nveg,
     fcanopy, and LAI/albedo on the never-observed barren-fallback tiles) is
     identical to v2 including fill masks; Cv changes on existing tiles are
     bounded and only occur on cells that gained tiles;
  3. VIC contract: Nveg <= count(Cv>0) <= Nveg + Nbare, Cv closure at 1e-6,
     root_fract closure at 1e-5 on vegetated tiles;
  4. all vegetation fields finite on every Cv > 0 tile;
  5. fcanopy strictly greater than 1e-4 wherever finite.

Writes one JSON per bundle; exits nonzero if any criterion fails.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import netCDF4
import numpy as np

N_CLASSES = 14
BARREN = 13

MONTH_FIELDS = ["LAI", "albedo", "fcanopy", "veg_rough", "displacement"]
CLASS_FIELDS = ["overstory", "rarc", "rmin", "RGL", "rad_atten",
                "wind_atten", "trunk_ratio", "wind_h"]
ZONE_FIELDS = ["root_depth", "root_fract"]
SANCTIONED = {"Cv", "Nveg", "fcanopy", "LAI", "albedo"}


def planes(var):
    """Iterate leading-index planes of a variable, yielding (index, 2-D array)."""
    lead = var.shape[:-2]
    if not lead:
        yield (), var[:]
        return
    for idx in np.ndindex(*lead):
        yield idx, var[idx]


def compare_variable(v3var, v2var):
    """Max abs diff over unmasked data plus fill-mask mismatch count."""
    max_diff = 0.0
    mask_mismatch = 0
    diff_count = 0
    for idx, p3 in planes(v3var):
        p2 = v2var[idx] if idx else v2var[:]
        m3 = np.ma.getmaskarray(p3)
        m2 = np.ma.getmaskarray(p2)
        mask_mismatch += int((m3 != m2).sum())
        a3 = np.ma.filled(p3.astype("f8"), np.nan)
        a2 = np.ma.filled(p2.astype("f8"), np.nan)
        both = np.isfinite(a3) & np.isfinite(a2)
        if both.any():
            d = np.abs(a3[both] - a2[both])
            max_diff = max(max_diff, float(d.max()))
            diff_count += int((d > 0).sum())
        finite_mismatch = np.isfinite(a3) != np.isfinite(a2)
        mask_mismatch += int((finite_mismatch & ~(m3 | m2)).sum())
    return max_diff, diff_count, mask_mismatch


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--v3", required=True)
    parser.add_argument("--v2", required=True)
    parser.add_argument("--dynamic-cv", required=True)
    parser.add_argument("--domain", required=True)
    parser.add_argument("--sidecar", required=True,
                        help="union_tile_added QA file written by the build")
    parser.add_argument("--json", required=True)
    parser.add_argument("--epsilon", type=float, default=1e-6)
    parser.add_argument("--fcanopy-floor", type=float, default=1.001e-4)
    parser.add_argument("--nbare", type=int, default=1)
    args = parser.parse_args()

    problems: list[str] = []
    report: dict = {"v3": args.v3, "v2": args.v2,
                    "dynamic_cv": args.dynamic_cv, "domain": args.domain}

    with netCDF4.Dataset(args.domain) as dom:
        active = np.ma.filled(dom["mask"][:], 0).astype(int) == 1
    report["active_cells"] = int(active.sum())

    v3 = netCDF4.Dataset(args.v3)
    v2 = netCDF4.Dataset(args.v2)
    with netCDF4.Dataset(args.sidecar) as qa:
        new = np.ma.filled(qa["union_tile_added"][:], -1).astype("i1") == 1
    report["new_tiles_total"] = int(new.sum())

    cv3 = np.nan_to_num(np.ma.filled(v3["Cv"][:], np.nan), nan=0.0)
    cv2 = np.nan_to_num(np.ma.filled(v2["Cv"][:], np.nan), nan=0.0)
    present3 = (cv3 > 0.0) & active
    present2 = (cv2 > 0.0) & active

    # tiles may only be added, never removed, and additions must match the flag
    removed = int((present2 & ~present3).sum())
    added = present3 & ~present2
    if removed:
        problems.append(f"{removed} v2 tiles lost in v3")
    if (added != new).any():
        problems.append("added tiles do not match the union_tile_added flag")
    report["tiles_removed"] = removed
    report["tiles_added"] = int(added.sum())

    # 1. dynamic-Cv compatibility, per year, unique cells and (cell,class) pairs
    with netCDF4.Dataset(args.dynamic_cv) as dyn:
        years = [int(y) for y in np.asarray(dyn["year"][:])]
        n_years = len(years)
        cell_bad = np.zeros((n_years,) + active.shape, dtype=bool)
        pair_bad = np.zeros(n_years, dtype=np.int64)
        for k in range(N_CLASSES):
            dcv = np.ma.filled(dyn["Cv"][:, k, :, :], 0.0) > 0.0
            miss = dcv & active & ~present3[k]
            pair_bad += miss.sum(axis=(1, 2))
            cell_bad |= miss
    compat = {str(years[i]): {"cells": int(cell_bad[i].sum()),
                              "cell_class_pairs": int(pair_bad[i])}
              for i in range(n_years)}
    report["dyncv_compat_violations_by_year"] = compat
    worst = max(v["cells"] for v in compat.values())
    if worst:
        problems.append(f"dynamic-Cv compatibility violated (worst year: {worst} cells)")

    # 2a. Cv regression: changes bounded and confined to gained cells
    gained = new.any(axis=0)
    dcv_exist = np.abs(np.where(present2, cv3 - cv2, 0.0))
    off_gain = float(np.where(gained, 0.0, dcv_exist).max())
    report["cv_change_on_existing_tiles_max"] = float(dcv_exist.max())
    report["cv_change_outside_gained_cells_max"] = off_gain
    if off_gain > 0:
        problems.append("Cv changed on cells that gained no tile")
    new_vals = cv3[new]
    report["new_tile_cv_min"] = float(new_vals.min()) if new_vals.size else None
    report["new_tile_cv_max"] = float(new_vals.max()) if new_vals.size else None
    if new_vals.size and new_vals.max() > 2 * args.epsilon:
        problems.append("new-tile Cv exceeds twice epsilon")

    # 2b. every non-sanctioned variable identical to v2
    identity = {}
    for name in v3.variables:
        if name in SANCTIONED:
            continue
        if name not in v2.variables:
            problems.append(f"variable {name} absent from v2")
            continue
        max_diff, diff_count, mask_mismatch = compare_variable(v3[name], v2[name])
        identical = max_diff == 0.0 and diff_count == 0 and mask_mismatch == 0
        identity[name] = identical
        if not identical:
            problems.append(
                f"{name} differs from v2 (max|diff|={max_diff:.3e}, "
                f"n={diff_count}, mask mismatches={mask_mismatch})")
    missing_in_v3 = sorted(set(v2.variables) - set(v3.variables))
    if missing_in_v3:
        problems.append(f"variables missing from v3: {missing_in_v3}")
    report["non_sanctioned_variables_identical"] = identity

    # 2c. sanctioned monthly fields: diffs confined to their sanctioned scope
    barren_fb = np.zeros(active.shape, dtype=bool)  # never-observed barren tiles
    for month in range(12):
        p2 = np.ma.filled(v2["LAI"][BARREN, month], np.nan)
        barren_fb |= new[BARREN] & ~np.isfinite(p2)
    report["barren_fallback_cells"] = int(barren_fb.sum())

    scope_violations = {}
    fcanopy_floor_delta_max = 0.0
    for name in ("LAI", "albedo", "fcanopy"):
        bad = 0
        for k in range(N_CLASSES):
            allowed = barren_fb if k == BARREN else np.zeros_like(barren_fb)
            for month in range(12):
                a3 = np.ma.filled(v3[name][k, month], np.nan)
                a2 = np.ma.filled(v2[name][k, month], np.nan)
                f3, f2 = np.isfinite(a3), np.isfinite(a2)
                changed = (f3 != f2) | (f3 & f2 & (a3 != a2))
                if name == "fcanopy":
                    floored = f3 & f2 & (a2 < args.fcanopy_floor) & \
                        (a3 == args.fcanopy_floor)
                    if floored.any():
                        fcanopy_floor_delta_max = max(
                            fcanopy_floor_delta_max,
                            float(np.abs(a3 - a2)[floored].max()))
                    changed &= ~floored
                bad += int((changed & ~allowed).sum())
        scope_violations[name] = bad
        if bad:
            problems.append(f"{name} changed outside its sanctioned scope ({bad})")
    report["sanctioned_field_scope_violations"] = scope_violations
    report["fcanopy_floor_delta_max"] = fcanopy_floor_delta_max

    # 2d. Nveg: v2 rule reproduced, diffs only on gained cells
    nveg3 = np.ma.filled(v3["Nveg"][:], -9999).astype(int)
    nveg2 = np.ma.filled(v2["Nveg"][:], -9999).astype(int)
    expected = np.count_nonzero(cv3[:BARREN] > 0.0, axis=0)
    rule_bad = int((nveg3[active] != expected[active]).sum())
    changed_off_gain = int(((nveg3 != nveg2) & active & ~gained).sum())
    report["nveg_rule_violations"] = rule_bad
    report["nveg_changed_cells"] = int(((nveg3 != nveg2) & active).sum())
    report["nveg_changed_outside_gained_cells"] = changed_off_gain
    if rule_bad:
        problems.append(f"Nveg violates the classes-1-13 rule on {rule_bad} cells")
    if changed_off_gain:
        problems.append(f"Nveg changed on {changed_off_gain} cells without new tiles")

    # 3. VIC contract
    tiles = np.count_nonzero(cv3 > 0.0, axis=0)
    over = int((tiles[active] > nveg3[active] + args.nbare).sum())
    under = int((tiles[active] < nveg3[active]).sum())
    report["nveg_bound_violations"] = {"over": over, "under": under}
    if over or under:
        problems.append(f"Nveg bounds violated: over={over} under={under}")
    closure = np.abs(cv3.sum(axis=0) - 1.0)
    bad_cv = int((closure[active] > 1e-6).sum())
    report["cv_closure_bad_cells_1e-6"] = bad_cv
    if bad_cv:
        problems.append(f"Cv closure fails on {bad_cv} cells at 1e-6")

    bad_root = 0
    barren_root_nonzero = 0
    for k in range(N_CLASSES):
        rs = np.zeros(active.shape)
        for zone in range(v3.dimensions["root_zone"].size):
            rs += np.nan_to_num(np.ma.filled(v3["root_fract"][k, zone], np.nan))
        sel = present3[k]
        if k == BARREN:
            barren_root_nonzero += int((np.abs(rs[sel]) > 1e-5).sum())
            continue
        bad_root += int((np.abs(rs[sel] - 1.0) > 1e-5).sum())
    report["root_fract_closure_bad_tiles_1e-5"] = bad_root
    report["barren_root_fract_nonzero_tiles"] = barren_root_nonzero
    if bad_root:
        problems.append(f"root_fract closure fails on {bad_root} vegetated tiles")

    # 4. finiteness on every Cv>0 tile; 5. fcanopy floor
    nonfinite = {}
    fcanopy_min = np.inf
    for name in MONTH_FIELDS + CLASS_FIELDS + ZONE_FIELDS:
        var = v3[name]
        n = 0
        for k in range(N_CLASSES):
            sel = present3[k]
            if not sel.any():
                continue
            if var.ndim == 3:
                arr = np.ma.filled(var[k].astype("f8"), np.nan)
                n += int((~np.isfinite(arr[sel])).sum())
            else:
                for j in range(var.shape[1]):
                    arr = np.ma.filled(var[k, j].astype("f8"), np.nan)
                    n += int((~np.isfinite(arr[sel])).sum())
                    if name == "fcanopy":
                        finite = np.isfinite(arr)
                        if finite.any():
                            fcanopy_min = min(fcanopy_min, float(arr[finite].min()))
        if n:
            nonfinite[name] = n
    report["non_finite_on_tiles"] = nonfinite
    if nonfinite:
        problems.append(f"non-finite vegetation fields on tiles: {nonfinite}")
    report["fcanopy_min_finite"] = fcanopy_min
    if not fcanopy_min > 1e-4:
        problems.append(f"fcanopy minimum {fcanopy_min} not strictly > 1e-4")

    report["status"] = "FAIL" if problems else "PASS"
    report["problems"] = problems
    Path(args.json).parent.mkdir(parents=True, exist_ok=True)
    with open(args.json, "w") as handle:
        json.dump(report, handle, indent=2, sort_keys=True)
    print(json.dumps(report, indent=2, sort_keys=True))
    if problems:
        print("AUDIT FAILED", file=sys.stderr)
        return 1
    print("AUDIT PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
