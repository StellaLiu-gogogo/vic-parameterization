"""Repair isolated SoilGrids bdod gaps without changing hydraulic parameters."""

from __future__ import annotations

import numpy as np
import xarray as xr


MINERAL_PARTICLE_DENSITY_KG_M3 = 2650.0


def repair_missing_bulk_density(dataset: xr.Dataset) -> xr.Dataset:
    """Derive missing active bulk density from porosity and mineral density."""
    output = dataset.copy(deep=True)
    active = np.broadcast_to(
        np.asarray(dataset["active_mask"], dtype=bool), dataset["bulk_density"].shape
    )
    bulk = np.asarray(dataset["bulk_density"], dtype=np.float64).copy()
    porosity = np.asarray(dataset["porosity"], dtype=np.float64)
    repair = active & ~np.isfinite(bulk) & np.isfinite(porosity)
    unresolved = active & ~np.isfinite(bulk) & ~np.isfinite(porosity)
    if np.any(unresolved):
        raise ValueError(f"Cannot repair {int(unresolved.sum())} cells with missing porosity")
    bulk[repair] = MINERAL_PARTICLE_DENSITY_KG_M3 * (1.0 - porosity[repair])
    output["bulk_density"] = xr.DataArray(
        bulk,
        dims=dataset["bulk_density"].dims,
        coords=dataset["bulk_density"].coords,
        attrs={
            **dataset["bulk_density"].attrs,
            "isolated_gapfill_formula": "2650 kg m-3 * (1 - porosity)",
        },
    )
    source = np.zeros(bulk.shape, dtype=np.uint8)
    source[active & ~repair] = 1
    source[repair] = 2
    output["bulk_density_source_flag"] = xr.DataArray(
        source,
        dims=dataset["bulk_density"].dims,
        coords=dataset["bulk_density"].coords,
        attrs={
            "flag_values": np.array([0, 1, 2], dtype=np.uint8),
            "flag_meanings": "inactive original_pipeline porosity_derived_mineral_density_2650",
        },
    )
    output.attrs.update(
        {
            "isolated_bulk_density_gapfill": "bulk_density=2650*(1-porosity)",
            "isolated_bulk_density_gapfill_count": int(repair.sum()),
            "isolated_bulk_density_gapfill_observation_based": "false",
        }
    )
    return output
