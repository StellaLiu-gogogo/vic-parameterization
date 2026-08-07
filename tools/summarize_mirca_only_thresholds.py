#!/usr/bin/env python3
"""Summarize MIRCA-only mismatch diagnostics by area threshold."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from netCDF4 import Dataset


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"refusing to overwrite {args.output}")
    report = {"area_warning": "max_ir + max_rf are separate non-simultaneous maxima", "years": []}
    for year in (2005, 2010, 2015):
        path = args.root / f"MIRCA_only_MODIS_raw12_zero_{year}_5min_domain_nogl_v2.nc"
        with Dataset(path) as dataset:
            values = np.ma.filled(dataset["diagnostic_separate_max_sum_ha"][:], np.nan)
        valid = np.isfinite(values) & (values > 0)
        total = float(np.sum(values[valid], dtype=np.float64))
        thresholds = {}
        for threshold in (0, 1, 10, 100, 1000):
            selected = valid & (values > threshold)
            selected_area = float(np.sum(values[selected], dtype=np.float64))
            thresholds[str(threshold)] = {
                "cells": int(selected.sum()),
                "diagnostic_area_ha": selected_area,
                "fraction_of_mismatch_diagnostic_area": selected_area / total,
            }
        report["years"].append({"year": year, "total_diagnostic_area_ha": total, "thresholds_ha": thresholds})
    args.output.parent.mkdir(parents=True, exist_ok=True)
    partial = args.output.with_suffix(args.output.suffix + ".partial")
    partial.write_text(json.dumps(report, indent=2) + "\n")
    partial.replace(args.output)
    print(f"wrote {args.output}")


if __name__ == "__main__":
    main()
