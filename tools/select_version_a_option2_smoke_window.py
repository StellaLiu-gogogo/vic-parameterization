#!/usr/bin/env python3
"""Select a compact high-signal window for the Version A O1/O2 smoke test."""

import argparse
import json
from pathlib import Path

import netCDF4
import numpy as np


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--option2", type=Path, required=True)
    parser.add_argument("--annual", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--size", type=int, default=4)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"refusing to overwrite {args.output}")
    with netCDF4.Dataset(args.option2) as option2, netCDF4.Dataset(args.annual) as annual:
        fallow = np.ma.filled(option2["seasonal_fallow_fraction"][:], np.nan)
        cv = np.ma.filled(annual["coverage"][0], np.nan)
        crop = np.nansum(cv[[11, 13, 14]], axis=0)
        diversity = np.sum(cv[[11, 13, 14]] > 1e-4, axis=0)
        valid_fallow = np.any(np.isfinite(fallow), axis=0)
        safe_fallow = np.where(np.isfinite(fallow), fallow, 0)
        amplitude = np.max(safe_fallow, axis=0) - np.min(safe_fallow, axis=0)
        amplitude[~valid_fallow] = np.nan
        eligible = np.isfinite(crop) & (crop > 0.1) & (diversity >= 2) & (amplitude > 0.1)
        score = np.where(eligible, amplitude + crop + 0.25 * diversity, -np.inf)
        center = np.unravel_index(np.argmax(score), score.shape)
        if not np.isfinite(score[center]):
            raise RuntimeError("no eligible high-signal smoke cell")
        half = args.size // 2
        y0 = int(min(max(center[0] - half, 0), score.shape[0] - args.size))
        x0 = int(min(max(center[1] - half, 0), score.shape[1] - args.size))
        ys, xs = slice(y0, y0 + args.size), slice(x0, x0 + args.size)
        payload = {
            "schema_version": 1,
            "selection_rule": "maximize fallow amplitude + annual crop + 0.25*crop-management diversity; require crop>0.1, diversity>=2, amplitude>0.1",
            "center": {
                "lat_index": int(center[0]), "lon_index": int(center[1]),
                "lat": float(option2["lat"][center[0]]), "lon": float(option2["lon"][center[1]]),
                "annual_crop_fraction": float(crop[center]),
                "management_class_count": int(diversity[center]),
                "seasonal_fallow_amplitude": float(amplitude[center]),
            },
            "window": {
                "lat_start": y0, "lat_stop": y0 + args.size,
                "lon_start": x0, "lon_stop": x0 + args.size,
                "lat_values": np.asarray(option2["lat"][ys]).tolist(),
                "lon_values": np.asarray(option2["lon"][xs]).tolist(),
            },
        }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2) + "\n")
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
