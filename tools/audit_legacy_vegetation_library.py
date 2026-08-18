#!/usr/bin/env python3
"""Extract class-wise vegetation-library values from a legacy VIC file."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import netCDF4
import numpy as np


VARIABLES = (
    "overstory",
    "rarc",
    "rmin",
    "RGL",
    "rad_atten",
    "wind_atten",
    "trunk_ratio",
    "wind_h",
    "veg_rough",
    "displacement",
)


def summarize(values: np.ndarray) -> dict:
    values = np.asarray(values)
    values = values[np.isfinite(values)]
    unique = np.unique(values)
    return {
        "count": int(values.size),
        "min": float(values.min()) if values.size else None,
        "max": float(values.max()) if values.size else None,
        "unique_count": int(unique.size),
        "unique_values": unique[:48].astype(float).tolist(),
        "unique_values_truncated": bool(unique.size > 48),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--parameter", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--cv-threshold", type=float, default=0.001)
    parser.add_argument("--row-stride", type=int, default=1)
    args = parser.parse_args()

    report = {
        "schema_version": 1,
        "parameter": str(Path(args.parameter).resolve()),
        "cv_threshold": args.cv_threshold,
        "row_stride": args.row_stride,
        "variables": {},
    }
    with netCDF4.Dataset(args.parameter) as ds:
        cv = np.ma.filled(ds["Cv"][:, :: args.row_stride, :], 0.0)
        for name in VARIABLES:
            var = ds[name]
            report["variables"][name] = {
                "dimensions": list(var.dimensions),
                "units": getattr(var, "units", None),
                "classes": {},
            }
            for veg_index in range(cv.shape[0]):
                present = cv[veg_index] > args.cv_threshold
                if var.ndim == 3:
                    values = np.ma.array(var[veg_index, :: args.row_stride, :])[present].compressed()
                    report["variables"][name]["classes"][str(veg_index + 1)] = summarize(values)
                else:
                    monthly = {}
                    for month in range(var.shape[1]):
                        values = np.ma.array(
                            var[veg_index, month, :: args.row_stride, :]
                        )[present].compressed()
                        monthly[str(month + 1)] = summarize(values)
                    report["variables"][name]["classes"][str(veg_index + 1)] = {
                        "monthly": monthly
                    }

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {output}")


if __name__ == "__main__":
    main()
