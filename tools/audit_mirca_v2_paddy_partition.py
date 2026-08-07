#!/usr/bin/env python3
"""Audit v2 irrigated paddy area against official irrigated MMCAG snapshots."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from netCDF4 import Dataset


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rice-root", type=Path, required=True)
    parser.add_argument("--ratio-root", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args()
    report = {"paddy_definition": "max over month of sum irrigated Rice1+Rice2+Rice3", "years": []}
    for year in (2000, 2005, 2010, 2015, 2020):
        ratio_path = args.ratio_root / f"MIRCA-OS_management_ratios_{year}_5min_domain_nogl.nc"
        with Dataset(ratio_path) as ratios:
            lat = np.asarray(ratios["lat"][:])
            lon = np.asarray(ratios["lon"][:])
            ir = np.asarray(ratios["mirca_max_ir_ha"][:], dtype=np.float32)
        monthly = np.zeros((12, lat.size, lon.size), dtype=np.float32)
        sources = []
        for season in (1, 2, 3):
            source = args.rice_root / str(year) / f"MIRCA-OS_Rice{season}_{year}_ir.nc"
            sources.append(str(source.resolve()))
            with Dataset(source) as dataset:
                source_lat = np.asarray(dataset["latitude"][:])
                source_lon = np.asarray(dataset["longitude"][:])
                if not np.allclose(source_lon, lon, rtol=0, atol=1e-10):
                    raise ValueError(f"longitude mismatch: {source}")
                selected = (source_lat >= lat.min() - 1e-10) & (source_lat <= lat.max() + 1e-10)
                if selected.sum() != lat.size or not np.allclose(source_lat[selected][::-1], lat, rtol=0, atol=1e-10):
                    raise ValueError(f"latitude mismatch: {source}")
                months = np.asarray(dataset["month"][:])
                if not np.array_equal(months, np.arange(1, 13)):
                    raise ValueError(f"month ordering mismatch: {source}")
                area = np.ma.filled(dataset["harvested_area"][:, selected, :], np.nan).astype(np.float32)
                monthly += np.nan_to_num(area, nan=0.0)[:, ::-1]
        paddy = monthly.max(axis=0)
        ratio = np.full(ir.shape, np.nan, dtype=np.float32)
        np.divide(paddy, ir, out=ratio, where=ir > 0)
        exceeds = paddy > ir + 1e-4
        no_ir = (paddy > 1e-4) & (ir <= 0)
        output = args.output_root / f"MIRCA-OS_v2_paddy_partition_{year}_5min_domain_nogl.nc"
        if output.exists():
            raise FileExistsError(f"refusing to overwrite {output}")
        output.parent.mkdir(parents=True, exist_ok=True)
        with Dataset(output, "w", format="NETCDF4") as target:
            target.createDimension("lat", lat.size)
            target.createDimension("lon", lon.size)
            target.createVariable("lat", "f8", ("lat",))[:] = lat
            target.createVariable("lon", "f8", ("lon",))[:] = lon
            compression = {"zlib": True, "complevel": 4, "shuffle": True, "fletcher32": True}
            for name, values in (("max_monthly_paddy_ha", paddy), ("paddy_fraction_of_max_ir", ratio)):
                target.createVariable(name, "f4", ("lat", "lon"), fill_value=np.nan, **compression)[:] = values
            target.createVariable("paddy_exceeds_max_ir", "i1", ("lat", "lon"), **compression)[:] = exceeds
            target.year = year
            target.definition = report["paddy_definition"]
            target.rice_sources = "|".join(sources)
            target.ir_source = str(ratio_path.resolve())
            target.production_status = "audit only; no clipping applied"
        report["years"].append({
            "year": year,
            "paddy_mha": float(paddy.sum() / 1e6),
            "max_ir_mha": float(ir.sum() / 1e6),
            "cells_paddy_exceeds_max_ir": int(exceeds.sum()),
            "cells_paddy_positive_max_ir_zero": int(no_ir.sum()),
            "maximum_paddy_to_ir_ratio": float(np.nanmax(ratio)),
            "output": str(output.resolve()),
        })
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    args.manifest.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
