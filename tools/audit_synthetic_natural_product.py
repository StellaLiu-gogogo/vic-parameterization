#!/usr/bin/env python3
"""Recompute closure QA for an existing synthetic-natural product."""

import argparse
import json
from pathlib import Path

import numpy as np
from netCDF4 import Dataset


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--product", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"refusing to overwrite {args.output}")
    with Dataset(args.product) as source:
        cv = np.ma.filled(source["Cv"][:], 0)
        method = np.asarray(source["synthetic_counterfactual_method"][:])
    with Dataset(args.candidate) as source:
        original = np.ma.filled(source["Cv"][:], 0)
    valid = original.sum(axis=0) > .5
    report = {
        "status": "passed" if np.max(np.abs(cv.sum(axis=0)[valid] - 1)) < 3e-7 else "failed",
        "maximum_valid_footprint_cv_closure_error": float(np.max(np.abs(cv.sum(axis=0)[valid] - 1))),
        "local_cells": int(np.sum(method == 1)),
        "nearest_cells": int(np.sum(method == 2)),
        "product": str(args.product.resolve()),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
