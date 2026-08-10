#!/usr/bin/env python3
"""Classify v6 physical failures by source and available predictors."""

import json
from argparse import ArgumentParser
from pathlib import Path

import numpy as np
import xarray as xr


parser = ArgumentParser()
parser.add_argument(
    "root", nargs="?", type=Path,
    default=Path("candidates/soil/vic_soil_soilgrids2_cosby_5m_bulk_density_complete_candidate_v6/tiles"),
)
parser.add_argument(
    "--output", type=Path,
    default=Path("diagnostics/soil/soil_v6_physical_failure_diagnosis.json"),
)
args = parser.parse_args()
ROOT = args.root
counts = {
    "phi_invalid": 0,
    "moisture_order": 0,
    "moisture_zero": 0,
    "phi_invalid_texture_valid": 0,
    "moisture_invalid_texture_valid": 0,
}
by_source = {name: {} for name in ("phi_invalid", "moisture_order", "moisture_zero")}
samples = {name: [] for name in ("phi_invalid", "moisture_order", "moisture_zero")}
for path in sorted(ROOT.glob("*.nc")):
    with xr.open_dataset(path, decode_cf=False) as dataset:
        active2 = np.asarray(dataset["active_mask"], dtype=bool)
        active = np.broadcast_to(active2, dataset["phi_s"].shape)
        phi = np.asarray(dataset["phi_s"], dtype=np.float64)
        wp = np.asarray(dataset["Wpwp_FRACT"], dtype=np.float64)
        wcr = np.asarray(dataset["Wcr_FRACT"], dtype=np.float64)
        wfc = np.asarray(dataset["Wfc_FRACT"], dtype=np.float64)
        flags = np.asarray(dataset["soil_parameter_source_flag"], dtype=np.uint8)
        texture_valid = np.logical_and.reduce([
            np.isfinite(np.asarray(dataset[name], dtype=np.float64))
            & (np.asarray(dataset[name], dtype=np.float64) >= 0)
            for name in ("sand_percent", "silt_percent", "clay_percent")
        ])
        failures = {
            "phi_invalid": active & (~np.isfinite(phi) | (phi <= 0)),
            "moisture_order": active & ((wp > wcr) | (wcr > wfc) | (wfc > 1) | (wp < 0)),
            "moisture_zero": active & ((wp <= 0) | (wcr <= 0) | (wfc <= 0)),
        }
        counts["phi_invalid_texture_valid"] += int(np.count_nonzero(failures["phi_invalid"] & texture_valid))
        moisture_invalid = failures["moisture_order"] | failures["moisture_zero"]
        counts["moisture_invalid_texture_valid"] += int(np.count_nonzero(moisture_invalid & texture_valid))
        for name, failed in failures.items():
            counts[name] += int(failed.sum())
            values, value_counts = np.unique(flags[failed], return_counts=True)
            for value, count in zip(values, value_counts):
                key = str(int(value))
                by_source[name][key] = by_source[name].get(key, 0) + int(count)
            for layer, y, x in np.argwhere(failed)[:max(0, 8-len(samples[name]))]:
                samples[name].append({
                    "tile": path.name, "layer": int(layer),
                    "lat": float(dataset.lat[y]), "lon": float(dataset.lon[x]),
                    "source_flag": int(flags[layer, y, x]),
                    "phi_s": float(phi[layer, y, x]), "Wpwp": float(wp[layer, y, x]),
                    "Wcr": float(wcr[layer, y, x]), "Wfc": float(wfc[layer, y, x]),
                    "texture_valid": bool(texture_valid[layer, y, x]),
                })

destination = args.output
destination.parent.mkdir(parents=True, exist_ok=True)
destination.write_text(json.dumps({"counts": counts, "by_source": by_source, "samples": samples}, indent=2) + "\n")
