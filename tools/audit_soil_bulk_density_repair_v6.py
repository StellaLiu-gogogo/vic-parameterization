#!/usr/bin/env python3
"""Verify that v6 differs from v5 only by the documented bdod repair."""

from pathlib import Path

import numpy as np
import xarray as xr


V5 = Path("candidates/soil/vic_soil_soilgrids2_cosby_5m_canonical_masked_candidate_v5/tiles")
V6 = Path("candidates/soil/vic_soil_soilgrids2_cosby_5m_bulk_density_complete_candidate_v6/tiles")
repairs = 0
bad_formula = 0
changed_other = []
for repaired_path in sorted(V6.glob("*.nc")):
    with xr.open_dataset(V5 / repaired_path.name) as original, xr.open_dataset(repaired_path) as repaired:
        repairs += int(repaired.attrs["isolated_bulk_density_gapfill_count"])
        selected = repaired["bulk_density_source_flag"].values == 2
        expected = 2650.0 * (1.0 - repaired["porosity"].values[selected])
        bad_formula += int(np.count_nonzero(~np.isclose(
            repaired["bulk_density"].values[selected], expected, rtol=0, atol=1e-6
        )))
        for name in original.data_vars:
            if name != "bulk_density" and not np.array_equal(
                original[name].values, repaired[name].values, equal_nan=True
            ):
                changed_other.append((repaired_path.name, name))

print({
    "repair_count": repairs,
    "bad_formula_count": bad_formula,
    "changed_non_bulk_variables": len(changed_other),
    "changed_samples": changed_other[:5],
})
if repairs != 9035 or bad_formula or changed_other:
    raise SystemExit(1)
