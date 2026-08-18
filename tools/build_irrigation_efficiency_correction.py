#!/usr/bin/env python3
"""Correct the irrigation efficiency convention in an irrigation parameter file.

VIC consumes ``irrigation_efficiency`` twice, and both uses require a value in
(0, 1]:

* ``irr_use.c:95``  ``demand *= (1 / efficiency)`` -- withdrawal exceeds the crop
  requirement only when efficiency is below one;
* ``irr_use.c:103`` ``wu_force[...].consumption_frac = efficiency`` -- the same
  number becomes the consumed fraction, and ``wu_run_local.c:292`` computes
  ``returned = withdrawn * (1 - consumption_frac)``.

The candidate and the legacy file both store the reciprocal: their own
``long_name`` reads "Water withdrawal per unit irrigation requirement", and the
values run 1.389 to 4.348.  A ten-day A/B run (Slurm 42086803) showed the
consequence directly -- with the stored values, consumption reached 135% of
withdrawal and return flow went negative in 415,091 cells, while the reciprocal
gave 52.7% consumption, 47.3% return and no negative cells.  VIC's own
``OUT_WATER_ERROR`` was byte-identical between the two runs, so the defect is
silent.

This tool writes a corrected copy; it never modifies the input.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import xarray as xr

from vic_parameter.irrigation_parameters import validate_dataset


def sha256sum(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--source", type=Path, required=True,
                   help="irrigation parameter file to correct (never modified)")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--variable", default="irrigation_efficiency")
    p.add_argument("--qa", type=Path, default=None)
    args = p.parse_args()

    ds = xr.open_dataset(args.source, mask_and_scale=False)
    var = ds[args.variable]
    fill = var.attrs.get("_FillValue", -1.0)
    values = var.values.astype(np.float64)

    valid = np.isfinite(values) & (values != fill)
    if (values[valid] <= 0).any():
        raise SystemExit("source holds non-positive efficiencies; cannot invert")

    before = {"min": float(values[valid].min()), "max": float(values[valid].max()),
              "mean": float(values[valid].mean()), "count": int(valid.sum())}

    corrected = values.copy()
    corrected[valid] = 1.0 / values[valid]
    after = {"min": float(corrected[valid].min()), "max": float(corrected[valid].max()),
             "mean": float(corrected[valid].mean())}

    if corrected[valid].max() > 1.0:
        raise SystemExit(f"corrected values exceed 1.0 (max {after['max']}); source was not a pure reciprocal")

    out_ds = ds.copy(deep=True)
    out_ds[args.variable].values = corrected.astype(var.dtype)
    out_ds[args.variable].attrs.update({
        "long_name": "Irrigation efficiency (crop requirement per unit withdrawal)",
        "units": "mm mm-1",
        "valid_range": [0.0, 1.0],
        "correction": (
            "Reciprocal of the source value. The source stored withdrawal per unit "
            "requirement (1/efficiency); VIC's irr_use.c uses this variable both as "
            "demand *= 1/efficiency and as the consumed fraction, and both require "
            "a value in (0, 1]."
        ),
        "source_variable_long_name": str(var.attrs.get("long_name")),
        "source_value_range": [before["min"], before["max"]],
    })

    generated = datetime.now(timezone.utc).isoformat(timespec="seconds")
    out_ds.attrs.update({
        "title": "VIC global 5 arc-minute irrigation parameters, efficiency convention corrected",
        "derived_from": str(args.source),
        "derived_from_sha256": sha256sum(args.source),
        "modification": f"{args.variable} replaced by its reciprocal; all other variables copied unchanged",
        "modification_rationale": (
            "VIC irr_use.c:95 computes demand *= (1/efficiency) and irr_use.c:103 assigns "
            "the same value to consumption_frac, which wu_run_local.c:292 uses as "
            "returned = withdrawn * (1 - consumption_frac). Values above 1 make the model "
            "withdraw less than the crop needs and produce negative return flow."
        ),
        "evidence": (
            "Ten-day global A/B run, Slurm 42086803, 2010-07-01..10, cold start. "
            "Source values: consumed/withdrawn 1.3519, returned/withdrawn -0.3519, "
            "415091 cells with negative return flow. Reciprocal: 0.5266, +0.4734, "
            "0 negative cells. OUT_WATER_ERROR identical in both, so the defect is silent."
        ),
        "not_produced_by_this_correction": (
            "Every other variable, including groundwater_fraction, veg_class and paddy, "
            "comes unchanged from the source file, which this project did not produce."
        ),
        "generated_utc": generated,
    })

    verdict = validate_dataset(out_ds)
    if not verdict.passed:
        raise SystemExit(f"corrected file fails the irrigation contract: {verdict.checks}")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    encoding = {v: {"zlib": True, "complevel": 4} for v in out_ds.data_vars}
    for v in out_ds.data_vars:
        if "_FillValue" in out_ds[v].attrs:
            encoding[v]["_FillValue"] = out_ds[v].attrs.pop("_FillValue")
    out_ds.to_netcdf(args.out, encoding=encoding)

    report = {
        "source": str(args.source), "source_sha256": sha256sum(args.source),
        "output": str(args.out), "output_sha256": sha256sum(args.out),
        "variable": args.variable, "operation": "reciprocal",
        "before": before, "after": after,
        "variables_unchanged": [v for v in ds.data_vars if v != args.variable],
        "contract_validation": {"passed": verdict.passed, "checks": verdict.checks},
        "generated_utc": generated,
    }
    qa = args.qa or Path("manifests/human_impact/irrigation_efficiency_correction.json")
    qa.parent.mkdir(parents=True, exist_ok=True)
    qa.write_text(json.dumps(report, indent=2))
    print(json.dumps({k: report[k] for k in ("before", "after", "variables_unchanged")}, indent=1))
    print(f"wrote {args.out}\nQA -> {qa}", flush=True)


if __name__ == "__main__":
    main()
