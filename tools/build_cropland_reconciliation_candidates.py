#!/usr/bin/env python3
"""Build common-year MODIS-MIRCA cropland reconciliation candidates."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from netCDF4 import Dataset

from vic_parameter.human_impact.reconcile import occupancy_targets, reconcile_raw_classes


CANDIDATES = ("L", "M", "U")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--annual-root", type=Path, required=True)
    parser.add_argument("--ratio-root", type=Path, required=True)
    parser.add_argument("--domain", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args()
    if args.manifest.exists():
        raise FileExistsError(f"refusing to overwrite {args.manifest}")
    with Dataset(args.domain) as domain:
        area = np.asarray(domain["area"][:], dtype=np.float64)
        active = np.ma.filled(domain["mask"][:], 0) > 0
        domain_lat = np.asarray(domain["lat"][:])
        domain_lon = np.asarray(domain["lon"][:])
    report = {"status": "candidate", "main_candidate": "L", "years": []}
    for year in (2005, 2010, 2015):
        annual_path = args.annual_root / f"MCD12Q1_LC_Type2_{year}_os40_v2.nc"
        ratio_path = args.ratio_root / f"MIRCA-OS_management_ratios_{year}_5min_domain_nogl.nc"
        output_path = args.output_root / f"MODIS_MIRCA_cropland_reconciliation_LMU_{year}_VIC14_domain_nogl.nc"
        if output_path.exists():
            raise FileExistsError(f"refusing to overwrite {output_path}")
        with Dataset(annual_path) as annual, Dataset(ratio_path) as ratios:
            lat = np.asarray(annual["lat"][:])
            lon = np.asarray(annual["lon"][:])
            if not np.allclose(lat, domain_lat, rtol=0, atol=1e-10) or not np.allclose(lon, domain_lon, rtol=0, atol=1e-10):
                raise ValueError(f"annual/domain coordinates differ for {year}")
            raw = np.ma.filled(annual["class_fraction"][:], 0).astype(np.float32)
            ir = np.asarray(ratios["mirca_max_ir_ha"][:], dtype=np.float32)
            rf = np.asarray(ratios["mirca_max_rf_ha"][:], dtype=np.float32)
        baseline_crop = raw[12] + raw[14]
        targets = occupancy_targets(baseline_crop, ir, rf, area)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        partial = output_path.with_suffix(output_path.suffix + ".partial")
        year_report = {"year": year, "output": str(output_path.resolve()), "candidates": {}}
        with Dataset(partial, "w", format="NETCDF4") as output:
            output.createDimension("candidate", 3)
            output.createDimension("veg_class", 14)
            output.createDimension("lat", lat.size)
            output.createDimension("lon", lon.size)
            candidate = output.createVariable("candidate", str, ("candidate",))
            candidate[:] = np.asarray(CANDIDATES, dtype=object)
            output.createVariable("veg_class", "i2", ("veg_class",))[:] = np.arange(1, 15)
            output.createVariable("lat", "f8", ("lat",))[:] = lat
            output.createVariable("lon", "f8", ("lon",))[:] = lon
            compression = {"zlib": True, "complevel": 4, "shuffle": True, "fletcher32": True}
            cv_out = output.createVariable("Cv", "f4", ("candidate", "veg_class", "lat", "lon"), fill_value=np.nan, **compression)
            diagnostic_names = (
                "requested_crop_fraction", "requested_increment", "realized_increment",
                "from_low_vegetation", "from_barren", "unmet_increment",
            )
            diagnostics = {
                name: output.createVariable(name, "f4", ("candidate", "lat", "lon"), fill_value=np.nan, **compression)
                for name in diagnostic_names
            }
            for variable in diagnostics.values():
                variable.units = "fraction of full grid cell"
            for index, name in enumerate(CANDIDATES):
                result = reconcile_raw_classes(raw, targets[name])
                cv = result["Cv"]
                cv[:, ~active] = np.nan
                cv_out[index] = cv
                diagnostics["requested_crop_fraction"][index] = np.where(active, targets[name], np.nan)
                for variable_name in diagnostic_names[1:]:
                    diagnostics[variable_name][index] = np.where(active, result[variable_name], np.nan)
                valid = active & np.isfinite(cv).any(axis=0)
                closure = np.nansum(cv, axis=0)
                weights = area / 1.0e4
                year_report["candidates"][name] = {
                    "requested_increment_area_ha": float(np.sum(result["requested_increment"][active] * weights[active])),
                    "realized_increment_area_ha": float(np.sum(result["realized_increment"][active] * weights[active])),
                    "low_vegetation_donor_area_ha": float(np.sum(result["from_low_vegetation"][active] * weights[active])),
                    "barren_donor_area_ha": float(np.sum(result["from_barren"][active] * weights[active])),
                    "unmet_increment_area_ha": float(np.sum(result["unmet_increment"][active] * weights[active])),
                    "unmet_cells_gt_1e-7": int(np.sum(active & (result["unmet_increment"] > 1e-7))),
                    "maximum_cv_closure_error": float(np.max(np.abs(closure[valid] - 1))),
                }
            output.title = "Human-impact MODIS-MIRCA cropland reconciliation candidates"
            output.year = year
            output.candidate_definition = "L lower=max(ir,rf); M midpoint; U upper=min(cell area,ir+rf); each max with MODIS raw12+14"
            output.donor_definition = "raw6-10 proportional low-vegetation pool first; raw15 barren second; forest wetland urban protected"
            output.class_definition = "VIC vegetation classes are one-based 1-14; class 12 crop, 13 urban, 14 barren; no VIC class 0"
            output.product_status = "candidate diagnostics; not yet accepted as VIC production input"
            output.modis_source = str(annual_path.resolve())
            output.mirca_source = str(ratio_path.resolve())
        partial.replace(output_path)
        report["years"].append(year_report)
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    partial_manifest = args.manifest.with_suffix(args.manifest.suffix + ".partial")
    partial_manifest.write_text(json.dumps(report, indent=2) + "\n")
    partial_manifest.replace(args.manifest)
    print(f"wrote {len(report['years'])} reconciliation products and {args.manifest}")


if __name__ == "__main__":
    main()
