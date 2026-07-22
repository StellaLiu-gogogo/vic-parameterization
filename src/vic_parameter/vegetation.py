"""Derived VIC vegetation parameters."""

from __future__ import annotations

import numpy as np
import xarray as xr


def fcanopy_from_ndvi(
    ndvi: xr.DataArray,
    *,
    ndvi_bare: float = 0.1,
    ndvi_full: float = 0.8,
    minimum: float = 0.01,
    maximum: float = 1.0,
) -> xr.Dataset:
    """Derive fcanopy with the confirmed linear normalized-NDVI relation."""
    if not ndvi_bare < ndvi_full:
        raise ValueError("ndvi_bare must be lower than ndvi_full")
    if not 0 <= minimum < maximum <= 1:
        raise ValueError("fcanopy limits must satisfy 0 <= minimum < maximum <= 1")
    raw = (ndvi - ndvi_bare) / (ndvi_full - ndvi_bare)
    clipped = raw.clip(min=minimum, max=maximum)
    valid = np.isfinite(raw)
    result = xr.Dataset(
        {
            "fcanopy_unclipped": raw.astype("float32"),
            "fcanopy": clipped.astype("float32"),
            "clipped_to_minimum": (valid & (raw < minimum)).astype("uint8"),
            "clipped_to_maximum": (valid & (raw > maximum)).astype("uint8"),
        },
        attrs={
            "formula": "fcanopy = clip((NDVI - 0.1) / (0.8 - 0.1), 0.01, 1.0)",
            "relationship": "linear; normalized NDVI is not squared",
        },
    )
    result["fcanopy"].attrs.update(units="1", valid_min=minimum, valid_max=maximum)
    return result
