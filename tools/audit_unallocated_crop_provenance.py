#!/usr/bin/env python3
"""Separate no-MIRCA-support crop into MODIS baseline and Candidate-L increments."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from netCDF4 import Dataset


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split-root", type=Path, required=True)
    parser.add_argument("--candidate-root", type=Path, required=True)
    parser.add_argument("--domain", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"refusing to overwrite {args.output}")
    with Dataset(args.domain) as domain:
        area_ha = np.asarray(domain["area"][:], dtype=np.float64) / 1e4
        active = np.ma.filled(domain["mask"][:], 0) > 0
    records = []
    for year in range(2003, 2023):
        split_path = args.split_root / f"MIRCA-OS_v2_candidate_L_crop_split_{year}_5min_domain_nogl.nc"
        candidate_path = args.candidate_root / f"MODIS_MIRCA_v2_candidate_L_{year}_VIC14_domain_nogl.nc"
        with Dataset(split_path) as source:
            unallocated = np.ma.filled(source["unallocated_crop_fraction"][:], 0).astype(np.float32)
        with Dataset(candidate_path) as source:
            crop = np.ma.filled(source["Cv"][11], 0).astype(np.float32)
            realized = np.ma.filled(source["realized_increment"][:], 0).astype(np.float32)
        mask = active & (unallocated > 0)
        # Candidate Cv is normalized over terrestrial cover; realized_increment is
        # a full-cell raw fraction. This comparison is provenance, not subtraction.
        increment_on_unallocated = np.where(mask, realized, 0)
        records.append({
            "year": year,
            "unallocated_mha": float(np.sum(unallocated[mask] * area_ha[mask]) / 1e6),
            "candidate_increment_on_unallocated_mha_full_cell_basis": float(np.sum(increment_on_unallocated[mask] * area_ha[mask]) / 1e6),
            "cells": int(mask.sum()),
            "cells_with_candidate_increment": int(np.sum(mask & (realized > 1e-7))),
            "maximum_candidate_increment": float(np.max(realized[mask])) if np.any(mask) else 0.0,
            "maximum_candidate_crop_fraction": float(np.max(crop[mask])) if np.any(mask) else 0.0,
        })
    report = {
        "interpretation": "Candidate-L increment in no-support cells can be undone; MODIS raw crop has no recoverable natural class.",
        "records": records,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
