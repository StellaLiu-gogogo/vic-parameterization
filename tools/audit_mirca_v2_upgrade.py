#!/usr/bin/env python3
"""Audit MIRCA-OS v2 management snapshots and compare common years with v1."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from netCDF4 import Dataset


def digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def read(path: Path) -> tuple[np.ndarray, np.ndarray]:
    with Dataset(path) as dataset:
        return np.asarray(dataset["mirca_max_ir_ha"][:]), np.asarray(dataset["mirca_max_rf_ha"][:])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--v1-root", type=Path, required=True)
    parser.add_argument("--v2-root", type=Path, required=True)
    parser.add_argument("--domain", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"refusing to overwrite {args.output}")
    with Dataset(args.domain) as domain:
        cell_ha = np.asarray(domain["area"][:], dtype=np.float64) / 1e4
        active = np.ma.filled(domain["mask"][:], 0) > 0
    report = {"definition": "official MMCAG separate annual maxima", "years": []}
    for year in (2000, 2005, 2010, 2015, 2020):
        name = f"MIRCA-OS_management_ratios_{year}_5min_domain_nogl.nc"
        path = args.v2_root / name
        ir, rf = read(path)
        lower = np.maximum(ir, rf) / cell_ha
        record = {
            "year": year,
            "v2_sha256": digest(path),
            "ir_mha": float(ir[active].sum() / 1e6),
            "rf_mha": float(rf[active].sum() / 1e6),
            "support_cells": int(np.sum(active & ((ir + rf) > 0))),
            "lower_area_mha": float(np.sum(np.clip(lower[active], 0, 1) * cell_ha[active]) / 1e6),
            "cells_ir_plus_rf_gt_cell_area": int(np.sum(active & ((ir + rf) > cell_ha + 1e-5))),
            "cells_max_ir_rf_gt_cell_area": int(np.sum(active & (np.maximum(ir, rf) > cell_ha + 1e-5))),
        }
        old_path = args.v1_root / name
        if old_path.exists():
            old_ir, old_rf = read(old_path)
            old_lower = np.maximum(old_ir, old_rf) / cell_ha
            changed = active & ((ir != old_ir) | (rf != old_rf))
            record["v1_comparison"] = {
                "changed_cells": int(changed.sum()),
                "delta_ir_mha": float((ir[active] - old_ir[active]).sum() / 1e6),
                "delta_rf_mha": float((rf[active] - old_rf[active]).sum() / 1e6),
                "delta_clipped_lower_area_mha": float(
                    np.sum((np.clip(lower[active], 0, 1) - np.clip(old_lower[active], 0, 1)) * cell_ha[active]) / 1e6
                ),
            }
        report["years"].append(record)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
