#!/usr/bin/env python3
"""Locate and quantify the current global soil QA failures."""

import json
from pathlib import Path

from netCDF4 import Dataset
import numpy as np


P = "candidates/soil/vic_soil_soilgrids2_cosby_5m_image_driver_smoke_candidate_v2/vic_global_5min_soilgrids2_cosby_image_driver_smoke_candidate_v2.nc"
D = "/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_domain_nogl.nc"
with Dataset(P) as ds, Dataset(D) as domain:
    ds.set_auto_mask(False)
    mask = domain.variables["mask"][:] > 0
    lat = ds.variables["lat"][:]
    lon = ds.variables["lon"][:]
    totals = {"phi_missing": 0, "order": 0}
    max_errors = {"max_moist": 0.0, "init_moist": 0.0, "wp_minus_wcr": 0.0, "wcr_minus_wfc": 0.0}
    samples = []
    for start in range(0, mask.shape[0], 120):
        stop = min(start + 120, mask.shape[0])
        active2 = mask[start:stop]
        active3 = np.broadcast_to(active2, (3,) + active2.shape)
        values = {name: np.asarray(ds.variables[name][:, start:stop, :]) for name in (
            "phi_s", "bulk_density", "soil_density", "depth", "max_moist", "init_moist",
            "Wpwp_FRACT", "Wcr_FRACT", "Wfc_FRACT",
        )}
        phi_bad = active3 & ~np.isfinite(values["phi_s"])
        totals["phi_missing"] += int(phi_bad.sum())
        for layer, y, x in np.argwhere(phi_bad)[:max(0, 5-len(samples))]:
            samples.append((int(layer), float(lat[start+y]), float(lon[x])))
        porosity = 1 - values["bulk_density"] / values["soil_density"]
        max_error = np.abs(values["max_moist"] - porosity * values["depth"] * 1000)
        init_error = np.abs(values["init_moist"] - values["Wcr_FRACT"] * values["max_moist"])
        max_errors["max_moist"] = max(max_errors["max_moist"], float(np.nanmax(max_error[active3])))
        max_errors["init_moist"] = max(max_errors["init_moist"], float(np.nanmax(init_error[active3])))
        wp_delta = values["Wpwp_FRACT"] - values["Wcr_FRACT"]
        wcr_delta = values["Wcr_FRACT"] - values["Wfc_FRACT"]
        max_errors["wp_minus_wcr"] = max(max_errors["wp_minus_wcr"], float(np.nanmax(wp_delta[active3])))
        max_errors["wcr_minus_wfc"] = max(max_errors["wcr_minus_wfc"], float(np.nanmax(wcr_delta[active3])))
        totals["order"] += int(np.count_nonzero(active3 & ((wp_delta > 0) | (wcr_delta > 0))))
    payload = {"totals": totals, "max_errors": max_errors, "phi_missing_samples": samples}
    Path("diagnostics/soil/global_soil_qa_v2_diagnosis.json").write_text(
        json.dumps(payload, indent=2) + "\n"
    )
