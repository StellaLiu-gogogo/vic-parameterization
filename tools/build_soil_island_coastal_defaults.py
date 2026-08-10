#!/usr/bin/env python3
"""Build latitude-band soil defaults from valid island/coastal candidate cells."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

import numpy as np
from scipy.ndimage import distance_transform_edt, label
import xarray as xr


VARIABLES = (
    "expt", "Ksat", "porosity", "phi_s", "bubble", "quartz",
    "bulk_density", "Wfc_FRACT", "Wpwp_FRACT", "Wcr_FRACT",
    "resid_moist",
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", type=Path)
    parser.add_argument("domain", type=Path)
    parser.add_argument("tile_root", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)

    layout = json.loads(args.manifest.read_text())
    ny, nx = layout["domain_shape"]["lat"], layout["domain_shape"]["lon"]
    with xr.open_dataset(args.domain) as domain:
        active = np.asarray(domain["mask"]) > 0
        lat = np.asarray(domain.lat)
    components, _ = label(active, np.ones((3, 3), dtype=int))
    sizes = np.bincount(components.ravel())
    reference = active & ((sizes[components] < 10000) | (distance_transform_edt(active) <= 3))
    bands = {
        "tropical": np.abs(lat) < 23.5,
        "temperate": (np.abs(lat) >= 23.5) & (np.abs(lat) < 60),
        "high_latitude": np.abs(lat) >= 60,
    }
    samples = {band: {name: [[] for _ in range(3)] for name in VARIABLES} for band in bands}
    counts = {band: [0, 0, 0] for band in bands}
    for tile in layout["tiles"]:
        ys = slice(tile["row_start"], tile["row_stop"])
        xs = slice(tile["column_start"], tile["column_stop"])
        with xr.open_dataset(args.tile_root / f"{tile['tile_id']}.nc") as dataset:
            flags = np.asarray(dataset["soil_parameter_source_flag"])
            for band, latitude_mask in bands.items():
                spatial = reference[ys, xs] & latitude_mask[ys, None]
                for layer in range(3):
                    valid_source = spatial & (flags[layer] >= 1) & (flags[layer] <= 3)
                    counts[band][layer] += int(valid_source.sum())
                    for name in VARIABLES:
                        values = np.asarray(dataset[name])[layer]
                        selected = values[valid_source & np.isfinite(values)]
                        if selected.size:
                            samples[band][name][layer].append(selected)
    defaults = {}
    for band in bands:
        defaults[band] = {}
        for name in VARIABLES:
            defaults[band][name] = [
                float(np.median(np.concatenate(samples[band][name][layer])))
                for layer in range(3)
            ]
    payload = {
        "schema_version": 1,
        "method": "median_of_valid_soilgrids_cosby_island_or_coastal_reference_cells",
        "observation_based_at_target_cell": False,
        "latitude_bands": {"tropical": "abs(lat)<23.5", "temperate": "23.5<=abs(lat)<60", "high_latitude": "abs(lat)>=60"},
        "reference_definition": "land component <10000 cells OR distance to inactive mask <=3 cells",
        "reference_counts_by_layer": counts,
        "defaults": defaults,
        "inputs": {"domain": str(args.domain.resolve()), "tile_root": str(args.tile_root.resolve())},
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_suffix(args.output.suffix + ".partial")
    temporary.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    os.replace(temporary, args.output)


if __name__ == "__main__":
    main()
