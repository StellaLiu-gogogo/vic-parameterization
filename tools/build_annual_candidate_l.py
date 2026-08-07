#!/usr/bin/env python3
"""Build one annual Candidate-L reconciled VIC14 Cv product."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from netCDF4 import Dataset

from vic_parameter.human_impact.reconcile import interpolate_snapshots, reconcile_raw_classes


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--year", type=int, choices=range(2003, 2023), required=True)
    parser.add_argument("--annual-root", type=Path, required=True)
    parser.add_argument("--ratio-root", type=Path, required=True)
    parser.add_argument("--snapshot-years", type=int, nargs="+", default=[2000, 2005, 2010, 2015])
    parser.add_argument("--domain", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--summary", type=Path, required=True)
    args = parser.parse_args()
    for path in (args.output, args.summary):
        if path.exists():
            raise FileExistsError(f"refusing to overwrite {path}")
    annual_path = args.annual_root / f"MCD12Q1_LC_Type2_{args.year}_os40_v2.nc"
    with Dataset(args.domain) as domain:
        area = np.asarray(domain["area"][:], dtype=np.float64)
        active = np.ma.filled(domain["mask"][:], 0) > 0
        domain_lat = np.asarray(domain["lat"][:])
        domain_lon = np.asarray(domain["lon"][:])
    lower_snapshots = {}
    ratio_sources = []
    snapshot_years = tuple(args.snapshot_years)
    if tuple(sorted(set(snapshot_years))) != snapshot_years or len(snapshot_years) < 2:
        raise ValueError("snapshot years must be unique, increasing, and contain at least two years")
    for snapshot_year in snapshot_years:
        ratio_path = args.ratio_root / f"MIRCA-OS_management_ratios_{snapshot_year}_5min_domain_nogl.nc"
        ratio_sources.append(str(ratio_path.resolve()))
        with Dataset(ratio_path) as ratios:
            ir = np.asarray(ratios["mirca_max_ir_ha"][:], dtype=np.float32)
            rf = np.asarray(ratios["mirca_max_rf_ha"][:], dtype=np.float32)
        lower_snapshots[snapshot_year] = np.clip(np.maximum(ir, rf) / (area / 1.0e4), 0, 1).astype(np.float32)
    lower, temporal_rule = interpolate_snapshots(args.year, lower_snapshots, snapshot_years)
    with Dataset(annual_path) as annual:
        lat = np.asarray(annual["lat"][:])
        lon = np.asarray(annual["lon"][:])
        if not np.allclose(lat, domain_lat, rtol=0, atol=1e-10) or not np.allclose(lon, domain_lon, rtol=0, atol=1e-10):
            raise ValueError("annual/domain coordinates differ")
        raw = np.ma.filled(annual["class_fraction"][:], 0).astype(np.float32)
    baseline_crop = raw[12] + raw[14]
    requested_crop = np.maximum(baseline_crop, lower)
    result = reconcile_raw_classes(raw, requested_crop)
    cv = result["Cv"]
    cv[:, ~active] = np.nan
    args.output.parent.mkdir(parents=True, exist_ok=True)
    partial = args.output.with_suffix(args.output.suffix + ".partial")
    with Dataset(partial, "w", format="NETCDF4") as output:
        output.createDimension("veg_class", 14)
        output.createDimension("lat", lat.size)
        output.createDimension("lon", lon.size)
        output.createVariable("veg_class", "i2", ("veg_class",))[:] = np.arange(1, 15)
        output.createVariable("lat", "f8", ("lat",))[:] = lat
        output.createVariable("lon", "f8", ("lon",))[:] = lon
        compression = {"zlib": True, "complevel": 4, "shuffle": True, "fletcher32": True}
        output.createVariable("Cv", "f4", ("veg_class", "lat", "lon"), fill_value=np.nan, **compression)[:] = cv
        fields = {"interpolated_mirca_lower_fraction": lower, "requested_crop_fraction": requested_crop, **{name: result[name] for name in ("requested_increment", "realized_increment", "from_low_vegetation", "from_barren", "unmet_increment")}}
        for name, values in fields.items():
            variable = output.createVariable(name, "f4", ("lat", "lon"), fill_value=np.nan, **compression)
            variable.units = "fraction of full grid cell"
            variable[:] = np.where(active, values, np.nan)
        output.title = "Annual human-impact Candidate-L reconciled VIC14 Cv"
        output.year = args.year
        output.temporal_rule = temporal_rule
        output.area_definition = "max(MODIS raw12+14, interpolated MIRCA max(max_ir,max_rf)/cell_area)"
        output.donor_definition = "raw6-10 proportional low vegetation first; raw15 barren second; protected classes unchanged"
        output.class_definition = "VIC classes 1-14; class12 crop, class13 urban, class14 barren; no class0"
        output.product_status = "annual Candidate L pending multiyear QA and VIC smoke tests"
        output.modis_source = str(annual_path.resolve())
        output.mirca_sources = "|".join(ratio_sources)
        output.mirca_snapshot_years = ",".join(map(str, snapshot_years))
    partial.replace(args.output)
    weights = area / 1.0e4
    valid = active & np.isfinite(cv).any(axis=0)
    closure = np.nansum(cv, axis=0)
    protected = (0, 1, 2, 3, 4, 5, 11, 13)
    report = {
        "year": args.year,
        "temporal_rule": temporal_rule,
        "output": str(args.output.resolve()),
        "sha256": sha256(args.output),
        "requested_increment_area_ha": float(np.sum(result["requested_increment"][active] * weights[active])),
        "realized_increment_area_ha": float(np.sum(result["realized_increment"][active] * weights[active])),
        "low_vegetation_donor_area_ha": float(np.sum(result["from_low_vegetation"][active] * weights[active])),
        "barren_donor_area_ha": float(np.sum(result["from_barren"][active] * weights[active])),
        "unmet_increment_area_ha": float(np.sum(result["unmet_increment"][active] * weights[active])),
        "unmet_cells_gt_1e-7": int(np.sum(active & (result["unmet_increment"] > 1e-7))),
        "maximum_raw_fraction_conservation_error": float(np.max(np.abs(result["raw"].sum(axis=0) - raw.sum(axis=0)))),
        "maximum_protected_class_change": float(np.max(np.abs(result["raw"][list(protected)] - raw[list(protected)]))),
        "maximum_cv_closure_error": float(np.max(np.abs(closure[valid] - 1))),
    }
    args.summary.parent.mkdir(parents=True, exist_ok=True)
    partial_summary = args.summary.with_suffix(args.summary.suffix + ".partial")
    partial_summary.write_text(json.dumps(report, indent=2) + "\n")
    partial_summary.replace(args.summary)
    print(f"wrote {args.output} and {args.summary}")


if __name__ == "__main__":
    main()
