#!/usr/bin/env python3
"""Compare isolated VIC routing smoke outputs and write a compact JSON report."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import xarray as xr


DEFAULT_LABELS = ("baseline", "dateline6", "dateline6_slope1e-5")


def only_output(directory: Path) -> Path:
    matches = sorted(directory.glob("*.nc"))
    if len(matches) != 1:
        raise ValueError(f"expected one NetCDF in {directory}, found {len(matches)}")
    return matches[0]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--smoke-root", type=Path, required=True)
    parser.add_argument("--output-json", type=Path, required=True)
    parser.add_argument(
        "--time-steps", type=int,
        help="Compare only the first N timesteps from every candidate.",
    )
    parser.add_argument(
        "--candidate",
        action="append",
        help="Optional LABEL=RESULT_DIRECTORY; first candidate is the comparison reference.",
    )
    args = parser.parse_args()
    smoke_root = args.smoke_root.resolve()
    if args.candidate:
        candidates = []
        for item in args.candidate:
            label, separator, directory = item.partition("=")
            if not separator or not label or not directory:
                raise ValueError(f"invalid --candidate {item!r}; expected LABEL=DIRECTORY")
            candidates.append((label, Path(directory)))
    else:
        candidates = [
            (label, smoke_root / f"2010_daily_{label}" / "results")
            for label in DEFAULT_LABELS
        ]
    if len(candidates) < 2:
        raise ValueError("at least two smoke candidates are required")
    arrays: dict[str, np.ndarray] = {}
    finite_masks: dict[str, np.ndarray] = {}
    files: dict[str, str] = {}
    value_qa = {}
    for label, directory in candidates:
        path = only_output(directory)
        with xr.open_dataset(path, decode_times=False) as ds:
            if "OUT_DISCHARGE" not in ds:
                raise KeyError(f"OUT_DISCHARGE missing from {path}")
            variable = ds["OUT_DISCHARGE"]
            if args.time_steps is not None:
                if args.time_steps < 1 or variable.sizes["time"] < args.time_steps:
                    raise ValueError(f"invalid --time-steps for {path}")
                variable = variable.isel(time=slice(0, args.time_steps))
            values = np.asarray(variable.values, dtype=np.float64)
            finite = np.isfinite(values)
            if not finite.any():
                raise ValueError(f"no finite discharge in {path}")
            arrays[label] = values
            finite_masks[label] = finite
            files[label] = str(path)
            value_qa[label] = {
                "finite_values": int(finite.sum()),
                "inactive_or_fill_values": int((~finite).sum()),
                "negative_finite_values": int((finite & (values < 0)).sum()),
                "minimum_finite": float(values[finite].min()),
                "maximum_finite": float(values[finite].max()),
            }
    reference = candidates[0][0]
    baseline = arrays[reference]
    baseline_finite = finite_masks[reference]
    comparisons = {}
    for label, _ in candidates[1:]:
        if arrays[label].shape != baseline.shape:
            raise ValueError(f"shape mismatch for {label}")
        if not np.array_equal(finite_masks[label], baseline_finite):
            raise ValueError(f"finite/fill mask mismatch for {label}")
        delta = arrays[label][baseline_finite] - baseline[baseline_finite]
        comparisons[label] = {
            "changed_values": int(np.count_nonzero(delta)),
            "mean_absolute_difference": float(np.mean(np.abs(delta))),
            "maximum_absolute_difference": float(np.max(np.abs(delta))),
            "signed_sum_difference": float(np.sum(delta)),
        }
    report = {
        "files": files,
        "reference_candidate": reference,
        "compared_time_steps": args.time_steps,
        "value_qa": value_qa,
        "comparisons_to_baseline": comparisons,
        "interpretation": (
            "Non-finite values are accepted only where all candidates share the "
            "same inactive/fill mask; negative finite discharge is reported, "
            "not silently discarded."
        ),
    }
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    if args.output_json.exists():
        raise FileExistsError(f"refusing to overwrite {args.output_json}")
    args.output_json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
