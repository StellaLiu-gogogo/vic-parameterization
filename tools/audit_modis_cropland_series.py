#!/usr/bin/env python3
"""Audit the complete human-impact MODIS cropland diagnostic series."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from netCDF4 import Dataset


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--summary-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"refusing to overwrite {args.output}")
    records = []
    reference_lat = reference_lon = None
    for year in range(2003, 2023):
        path = args.root / f"MODIS_LC_Type2_cropland_scenarios_{year}_5min_domain_nogl_v2.nc"
        summary_path = args.summary_root / f"modis_cropland_{year}_summary_v2.json"
        if not path.is_file() or not summary_path.is_file():
            raise FileNotFoundError(f"missing MODIS cropland product for {year}")
        summary = json.loads(summary_path.read_text())
        with Dataset(path) as dataset:
            if int(dataset.year) != year:
                raise ValueError(f"year metadata mismatch in {path}")
            lat = np.asarray(dataset["lat"][:])
            lon = np.asarray(dataset["lon"][:])
            if reference_lat is None:
                reference_lat, reference_lon = lat, lon
            elif not np.array_equal(lat, reference_lat) or not np.array_equal(lon, reference_lon):
                raise ValueError(f"coordinate mismatch in {path}")
            raw12 = np.asarray(dataset["crop_raw12"][:], dtype=np.float32)
            raw14 = np.asarray(dataset["crop_raw14"][:], dtype=np.float32)
            if np.any((raw12 < 0) | (raw12 > 1)) or np.any((raw14 < 0) | (raw14 > 1)):
                raise ValueError(f"fraction range failure in {path}")
            identity_errors = {}
            for label, share in (("25pct", 0.25), ("50pct", 0.5), ("75pct", 0.75)):
                candidate = np.asarray(dataset[f"crop_raw12_plus_{label}_raw14"][:])
                identity_errors[label] = float(np.max(np.abs(candidate - raw12 - share * raw14)))
            merged = np.asarray(dataset["crop_raw12_plus_raw14"][:])
            identity_errors["100pct"] = float(np.max(np.abs(merged - raw12 - raw14)))
            if max(identity_errors.values()) > 2.0e-7:
                raise ValueError(f"scenario identity failure in {path}: {identity_errors}")
        records.append(
            {
                "year": year,
                "path": str(path.resolve()),
                "bytes": path.stat().st_size,
                "sha256": sha256(path),
                "summary_path": str(summary_path.resolve()),
                "summary_sha256": sha256(summary_path),
                "raw12_area_ha": summary["crop_raw12_area_ha"],
                "raw14_area_ha": summary["crop_raw14_area_ha"],
                "raw14_positive_cells": summary["crop_raw14_positive_cells"],
                "maximum_scenario_identity_error": max(identity_errors.values()),
            }
        )
    report = {
        "status": "passed",
        "product_role": "human-impact diagnostic; does not replace natural-run VIC14 Cv",
        "years": [record["year"] for record in records],
        "all_raw14_zero": all(record["raw14_positive_cells"] == 0 for record in records),
        "records": records,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    partial = args.output.with_suffix(args.output.suffix + ".partial")
    partial.write_text(json.dumps(report, indent=2) + "\n")
    partial.replace(args.output)
    print(f"audited {len(records)} years; wrote {args.output}")


if __name__ == "__main__":
    main()
