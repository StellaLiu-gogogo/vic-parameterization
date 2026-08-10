"""Apply and audit the canonical VIC domain mask on soil candidate tiles."""

from __future__ import annotations

import numpy as np
import xarray as xr


REQUIRED_ACTIVE = (
    "Ksat", "porosity", "expt", "soil_depth", "Ds", "Dsmax", "Ws", "c",
)


def apply_canonical_mask(tile: xr.Dataset, canonical_mask: xr.DataArray) -> xr.Dataset:
    """Mask every spatial data variable while preserving coordinates and metadata."""
    mask = canonical_mask.astype(bool)
    output = tile.copy(deep=True)
    for name, variable in output.data_vars.items():
        if "lat" not in variable.dims or "lon" not in variable.dims:
            continue
        if np.issubdtype(variable.dtype, np.floating):
            output[name] = variable.where(mask)
        else:
            output[name] = variable.where(mask, other=0).astype(variable.dtype)
    output["active_mask"] = xr.DataArray(
        np.asarray(mask, dtype=np.uint8),
        dims=mask.dims,
        coords=mask.coords,
        attrs={"long_name": "canonical VIC active mask", "flag_values": np.array([0, 1], dtype=np.uint8)},
    )
    output.attrs.update({
        "canonical_domain_mask_applied": "true",
        "canonical_mask_policy": "all spatial floats fill outside; all spatial integer flags zero outside",
    })
    return output


def audit_canonical_mask(tile: xr.Dataset, canonical_mask: xr.DataArray) -> dict[str, object]:
    """Require exact mask identity, no outside values, and complete active essentials."""
    mask = np.asarray(canonical_mask, dtype=bool)
    errors: list[str] = []
    actual = np.asarray(tile["active_mask"], dtype=bool)
    if not np.array_equal(actual, mask):
        errors.append("active_mask_differs_from_canonical")
    outside_violations: dict[str, int] = {}
    for name, variable in tile.data_vars.items():
        if "lat" not in variable.dims or "lon" not in variable.dims or name == "active_mask":
            continue
        values = np.asarray(variable)
        expanded_mask = mask
        while expanded_mask.ndim < values.ndim:
            expanded_mask = np.expand_dims(expanded_mask, axis=0)
        expanded_mask = np.broadcast_to(expanded_mask, values.shape)
        if np.issubdtype(values.dtype, np.floating):
            count = int(np.count_nonzero(np.isfinite(values) & ~expanded_mask))
        else:
            count = int(np.count_nonzero((values != 0) & ~expanded_mask))
        if count:
            outside_violations[name] = count
    if outside_violations:
        errors.append("spatial_values_assigned_outside_canonical_mask")
    active_missing: dict[str, int] = {}
    for name in REQUIRED_ACTIVE:
        values = np.asarray(tile[name])
        expanded_mask = mask
        while expanded_mask.ndim < values.ndim:
            expanded_mask = np.expand_dims(expanded_mask, axis=0)
        expanded_mask = np.broadcast_to(expanded_mask, values.shape)
        count = int(np.count_nonzero(expanded_mask & ~np.isfinite(values)))
        if count:
            active_missing[name] = count
    if active_missing:
        errors.append("required_values_missing_inside_canonical_mask")
    return {
        "schema_version": 1,
        "ok": not errors,
        "errors": errors,
        "canonical_active_cell_count": int(mask.sum()),
        "actual_active_cell_count": int(actual.sum()),
        "outside_violations": outside_violations,
        "active_missing": active_missing,
    }
