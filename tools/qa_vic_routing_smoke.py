#!/usr/bin/env python3
"""Compare isolated VIC routing smoke outputs and write a compact JSON report."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import xarray as xr


LABELS = ("baseline", "dateline6", "dateline6_slope1e-5")


def only_output(directory: Path) -> Path:
    matches = sorted(directory.glob("*.nc"))
    if len(matches) != 1:
        raise ValueError(f"expected one NetCDF in {directory}, found {len(matches)}")
    return matches[0]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--smoke-root", type=Path, required=True)
    parser.add_argument("--output-json", type=Path, required=True)
    args = parser.parse_args()
    smoke_root = args.smoke_root.resolve()
    arrays: dict[str, np.ndarray] = {}
    files: dict[str, str] = {}
    for label in LABELS:
        path = only_output(smoke_root / f"2010_daily_{label}" / "results")
        with xr.open_dataset(path, decode_times=False) as ds:
            if "OUT_DISCHARGE" not in ds:
                raise KeyError(f"OUT_DISCHARGE missing from {path}")
            values = np.asarray(ds["OUT_DISCHARGE"].values, dtype=np.float64)
            if not np.isfinite(values).all():
                raise ValueError(f"non-finite discharge in {path}")
            arrays[label] = values
            files[label] = str(path)
    baseline = arrays["baseline"]
    comparisons = {}
    for label in LABELS[1:]:
        if arrays[label].shape != baseline.shape:
            raise ValueError(f"shape mismatch for {label}")
        delta = arrays[label] - baseline
        comparisons[label] = {
            "changed_values": int(np.count_nonzero(delta)),
            "mean_absolute_difference": float(np.mean(np.abs(delta))),
            "maximum_absolute_difference": float(np.max(np.abs(delta))),
            "signed_sum_difference": float(np.sum(delta)),
        }
    report = {"files": files, "comparisons_to_baseline": comparisons}
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    if args.output_json.exists():
        raise FileExistsError(f"refusing to overwrite {args.output_json}")
    args.output_json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
