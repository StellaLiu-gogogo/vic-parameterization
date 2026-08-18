#!/usr/bin/env python3
"""Independent QA for a Version A Option 2 monthly Cv file."""

import argparse
import json
from pathlib import Path

import netCDF4
import numpy as np


CROPS = (11, 13, 14)
BARREN = 15
UNCHANGED = tuple(index for index in range(16) if index not in (*CROPS, BARREN))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--annual", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--row-block", type=int, default=30)
    args = parser.parse_args()
    if args.report.exists():
        raise FileExistsError(f"refusing to overwrite {args.report}")
    metrics = {name: 0.0 for name in (
        "maximum_closure_error", "maximum_unchanged_class_difference",
        "maximum_crop_fallow_envelope_error", "maximum_barren_increment_fallow_error",
    )}
    counts = {"active_missing": 0, "inactive_finite": 0, "negative": 0, "fallow_negative": 0}
    with netCDF4.Dataset(args.input) as source, netCDF4.Dataset(args.annual) as annual:
        checks = {
            "dimensions": source["coverage"].shape[:2] == (12, 16),
            "class_axis": np.array_equal(source["veg_class"][:], np.arange(1, 17)),
            "coordinate_identity": all(np.allclose(source[name][:], annual[name][:], rtol=0, atol=1e-10) for name in ("lat", "lon")),
        }
        nlat = len(source.dimensions["lat"])
        for start in range(0, nlat, args.row_block):
            rows = slice(start, min(start + args.row_block, nlat))
            base = np.ma.filled(annual["coverage"][0, :, rows, :], np.nan).astype(np.float64)
            monthly = np.ma.filled(source["coverage"][:, :, rows, :], np.nan).astype(np.float64)
            fallow = np.ma.filled(source["seasonal_fallow_fraction"][:, rows, :], np.nan).astype(np.float64)
            active = np.all(np.isfinite(base), axis=0)
            active4 = np.broadcast_to(active, monthly.shape[:1] + monthly.shape[2:])
            counts["active_missing"] += int((active4[:, None] & ~np.isfinite(monthly)).sum())
            counts["inactive_finite"] += int(((~active4)[:, None] & np.isfinite(monthly)).sum())
            valid = monthly[:, :, active]
            counts["negative"] += int((valid < -1e-7).sum())
            counts["fallow_negative"] += int((fallow[:, active] < -1e-7).sum())
            closure = np.sum(valid, axis=1)
            metrics["maximum_closure_error"] = max(metrics["maximum_closure_error"], float(np.max(np.abs(closure - 1), initial=0)))
            unchanged = np.abs(
                monthly[:, list(UNCHANGED)][:, :, active]
                - base[list(UNCHANGED)][:, active][None]
            )
            metrics["maximum_unchanged_class_difference"] = max(metrics["maximum_unchanged_class_difference"], float(np.max(unchanged, initial=0)))
            envelope = np.sum(base[list(CROPS)], axis=0)
            active_crop = np.sum(monthly[:, CROPS], axis=1)
            metrics["maximum_crop_fallow_envelope_error"] = max(metrics["maximum_crop_fallow_envelope_error"], float(np.max(np.abs(active_crop[:, active] + fallow[:, active] - envelope[active]), initial=0)))
            barren_error = monthly[:, BARREN] - base[BARREN][None] - fallow
            metrics["maximum_barren_increment_fallow_error"] = max(metrics["maximum_barren_increment_fallow_error"], float(np.max(np.abs(barren_error[:, active]), initial=0)))
    checks.update({
        "all_active_finite": counts["active_missing"] == 0,
        "all_inactive_fill": counts["inactive_finite"] == 0,
        "nonnegative": counts["negative"] == counts["fallow_negative"] == 0,
        "closure": metrics["maximum_closure_error"] <= 2e-6,
        "unchanged_classes_exact": metrics["maximum_unchanged_class_difference"] == 0,
        "crop_fallow_envelope": metrics["maximum_crop_fallow_envelope_error"] <= 2e-6,
        "barren_increment_equals_fallow": metrics["maximum_barren_increment_fallow_error"] <= 2e-6,
    })
    passed = all(checks.values())
    payload = {"schema_version": 1, "status": "pass" if passed else "fail", "checks": checks, "metrics": metrics, "counts": counts}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(payload, indent=2) + "\n")
    print(json.dumps(payload, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
