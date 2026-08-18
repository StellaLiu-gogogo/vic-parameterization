#!/usr/bin/env python3
"""Audit one MIRCA-v2 monthly snapshot against an annual Version-A Cv16 field."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import netCDF4
import numpy as np

from vic_parameter.human_impact.monthly_landuse import crop_to_barren_monthly_cv


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--monthly", type=Path, required=True)
    parser.add_argument("--annual-cv", type=Path, required=True)
    parser.add_argument("--domain", type=Path, required=True)
    parser.add_argument("--year", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--y-chunk", type=int, default=60)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"refusing to overwrite {args.output}")

    monthly_area_mha = {name: np.zeros(12, dtype=np.float64) for name in ("rainfed", "irrigated", "paddy", "active_crop", "fallow")}
    paddy_gt_ir = np.zeros(12, dtype=np.int64)
    total_gt_cell = np.zeros(12, dtype=np.int64)
    excess_area_mha = np.zeros(12, dtype=np.float64)
    peak_mismatch = 0
    closure_failures = 0
    negative_fallow = 0
    crop_without_mirca_support = 0
    mirca_support_without_crop = 0
    active_cells = 0
    maximum_total_to_cell_ratio = 0.0
    maximum_closure_error = 0.0

    with (
        netCDF4.Dataset(args.monthly) as monthly,
        netCDF4.Dataset(args.annual_cv) as annual,
        netCDF4.Dataset(args.domain) as domain,
    ):
        nlat = len(monthly.dimensions["lat"])
        nlon = len(monthly.dimensions["lon"])
        if annual["Cv"].shape != (16, nlat, nlon):
            raise ValueError("annual Cv dimensions do not match monthly product")
        if domain["area"].shape != (nlat, nlon) or domain["mask"].shape != (nlat, nlon):
            raise ValueError("domain dimensions do not match monthly product")
        for coordinate in ("lat", "lon"):
            monthly_coordinate = np.asarray(monthly[coordinate][:], dtype=np.float64)
            annual_coordinate = np.asarray(annual[coordinate][:], dtype=np.float64)
            domain_coordinate = np.asarray(domain[coordinate][:], dtype=np.float64)
            if not (
                np.allclose(monthly_coordinate, annual_coordinate, rtol=0, atol=1e-10)
                and np.allclose(monthly_coordinate, domain_coordinate, rtol=0, atol=1e-10)
            ):
                raise ValueError(f"{coordinate} coordinates are not identical")
        if not np.array_equal(monthly["month"][:], np.arange(1, 13)):
            raise ValueError("monthly product must have ordered months 1..12")
        if not np.array_equal(annual["veg_class"][:], np.arange(1, 17)):
            raise ValueError("annual Cv must use Version-A classes 1..16")

        for start in range(0, nlat, args.y_chunk):
            stop = min(start + args.y_chunk, nlat)
            active = np.ma.filled(domain["mask"][start:stop], 0) > 0
            area_ha = np.asarray(domain["area"][start:stop], dtype=np.float64) / 1e4
            cv = np.ma.filled(annual["Cv"][:, start:stop], np.nan).astype(np.float64)
            rf = np.ma.filled(monthly["monthly_rf"][:, start:stop], 0).astype(np.float64)
            irrigated = np.ma.filled(monthly["monthly_ir"][:, start:stop], 0).astype(np.float64)
            paddy = np.ma.filled(monthly["monthly_paddy"][:, start:stop], 0).astype(np.float64)
            peak_recorded = np.ma.filled(monthly["max_simultaneous_total"][start:stop], 0).astype(np.float64)
            active_cells += int(active.sum())
            if np.any(~np.isfinite(rf)) or np.any(~np.isfinite(irrigated)) or np.any(~np.isfinite(paddy)):
                raise ValueError("monthly product contains nonfinite values")
            if np.any(rf < 0) or np.any(irrigated < 0) or np.any(paddy < 0):
                raise ValueError("monthly product contains negative values")
            total = rf + irrigated
            peak = total.max(axis=0)
            peak_mismatch += int(np.sum(active & (np.abs(peak - peak_recorded) > 1e-3)))
            crop_envelope = np.nansum(cv[[11, 13, 14]], axis=0)
            crop_without_mirca_support += int(np.sum(active & (crop_envelope > 0) & (peak <= 0)))
            mirca_support_without_crop += int(np.sum(active & (crop_envelope <= 0) & (peak > 0)))

            safe_cv = np.where(active[np.newaxis], cv, 0)
            safe_cv[15, ~active] = 1
            transformed, fallow = crop_to_barren_monthly_cv(safe_cv, rf, irrigated, paddy)
            closure_error = np.abs(transformed.sum(axis=1) - 1)
            maximum_closure_error = max(maximum_closure_error, float(closure_error[:, active].max(initial=0)))
            closure_failures += int(np.sum(closure_error[:, active] > 2e-6))
            negative_fallow += int(np.sum(fallow[:, active] < 0))

            for month in range(12):
                paddy_gt_ir[month] += int(np.sum(active & (paddy[month] > irrigated[month] + 1e-5)))
                exceed = active & (total[month] > area_ha + 1e-5)
                total_gt_cell[month] += int(exceed.sum())
                excess_area_mha[month] += float(np.maximum(total[month] - area_ha, 0)[active].sum() / 1e6)
                valid_area = area_ha[active]
                if valid_area.size:
                    maximum_total_to_cell_ratio = max(maximum_total_to_cell_ratio, float(np.max(total[month][active] / valid_area)))
                monthly_area_mha["rainfed"][month] += float(rf[month][active].sum() / 1e6)
                monthly_area_mha["irrigated"][month] += float(irrigated[month][active].sum() / 1e6)
                monthly_area_mha["paddy"][month] += float(paddy[month][active].sum() / 1e6)
                monthly_area_mha["active_crop"][month] += float((transformed[month, 11] + transformed[month, 13] + transformed[month, 14])[active].dot(area_ha[active]) / 1e6)
                monthly_area_mha["fallow"][month] += float(fallow[month][active].dot(area_ha[active]) / 1e6)

    payload = {
        "schema_version": 1,
        "status": "pass" if not (paddy_gt_ir.any() or peak_mismatch or closure_failures or negative_fallow) else "fail",
        "year": args.year,
        "inputs": {"monthly": str(args.monthly.resolve()), "annual_cv": str(args.annual_cv.resolve()), "domain": str(args.domain.resolve())},
        "active_cells": active_cells,
        "coordinate_identity": "pass",
        "monthly_area_mha": {name: values.tolist() for name, values in monthly_area_mha.items()},
        "paddy_gt_ir_cells_by_month": paddy_gt_ir.tolist(),
        "monthly_total_gt_cell_area_cells": total_gt_cell.tolist(),
        "monthly_excess_over_cell_area_mha": excess_area_mha.tolist(),
        "maximum_monthly_total_to_cell_area_ratio": maximum_total_to_cell_ratio,
        "peak_field_mismatch_cells": peak_mismatch,
        "annual_crop_cells_without_mirca_monthly_support": crop_without_mirca_support,
        "mirca_monthly_support_cells_without_annual_crop": mirca_support_without_crop,
        "option2_maximum_cv_closure_error": maximum_closure_error,
        "option2_closure_failure_records": closure_failures,
        "option2_negative_fallow_records": negative_fallow,
        "interpretation": "raw MIRCA area exceedances are diagnostics; Option 2 is constrained to the annual reconciled crop envelope",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return 0 if payload["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
