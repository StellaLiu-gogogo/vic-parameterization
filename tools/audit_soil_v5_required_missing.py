#!/usr/bin/env python3
"""Report missing required VIC fields on each tile's active mask."""

from argparse import ArgumentParser
from pathlib import Path

import numpy as np
import xarray as xr


parser = ArgumentParser()
parser.add_argument(
    "root",
    nargs="?",
    type=Path,
    default=Path("candidates/soil/vic_soil_soilgrids2_cosby_5m_canonical_masked_candidate_v5/tiles"),
)
args = parser.parse_args()
ROOT = args.root
VARIABLES = (
    "expt", "Ksat", "phi_s", "bubble", "quartz", "bulk_density",
    "Wcr_FRACT", "Wpwp_FRACT", "Wfc_FRACT", "porosity", "soil_depth",
    "Ds", "Dsmax", "Ws", "c",
)


counts = {name: 0 for name in VARIABLES}
affected = {name: 0 for name in VARIABLES}
samples = {name: [] for name in VARIABLES}
for path in sorted(ROOT.glob("*.nc")):
    with xr.open_dataset(path) as dataset:
        active = dataset["active_mask"].values.astype(bool)
        for name in VARIABLES:
            values = dataset[name].values
            active_view = np.broadcast_to(active, values.shape) if values.ndim == 3 else active
            bad = ~np.isfinite(values) & active_view
            count = int(bad.sum())
            if not count:
                continue
            counts[name] += count
            affected[name] += 1
            for index in np.argwhere(bad)[:max(0, 5 - len(samples[name]))]:
                if values.ndim == 3:
                    layer, y, x = index
                    samples[name].append(
                        (path.name, int(layer), float(dataset.lat[y]), float(dataset.lon[x]))
                    )
                else:
                    y, x = index
                    samples[name].append(
                        (path.name, float(dataset.lat[y]), float(dataset.lon[x]))
                    )

print("counts", counts)
print("affected_tiles", affected)
for name in VARIABLES:
    if counts[name]:
        print(name, samples[name])
