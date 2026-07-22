"""Reusable physics and coverage QA for monthly VIC vegetation fields."""

from __future__ import annotations

import numpy as np
import xarray as xr


PHYSICAL_RANGES = {
    "lai": (0.0, 10.0),
    "albedo": (0.0, 1.0),
    "albedo_wsa": (0.0, 1.0),
    "ndvi": (-0.2, 1.0),
    "fcanopy": (0.01, 1.0),
}


def vegetation_field_report(
    field: xr.DataArray,
    *,
    variable: str,
    expected_temporal_days: int | None = None,
    valid_temporal_days: xr.DataArray | None = None,
) -> dict:
    if variable not in PHYSICAL_RANGES:
        raise ValueError(f"No physical range configured for {variable}")
    lower, upper = PHYSICAL_RANGES[variable]
    values = field.values
    finite = np.isfinite(values)
    outside = finite & ((values < lower) | (values > upper))
    report = {
        "variable": variable,
        "physical_range": [lower, upper],
        "total_cells": int(values.size),
        "finite_cells": int(finite.sum()),
        "finite_fraction": float(finite.mean()),
        "outside_physical_range_cells": int(outside.sum()),
        "minimum": float(values[finite].min()) if finite.any() else None,
        "maximum": float(values[finite].max()) if finite.any() else None,
    }
    if valid_temporal_days is not None:
        days = valid_temporal_days.values
        supported = np.isfinite(days) & (days > 0)
        report["supported_cells"] = int(supported.sum())
        report["mean_valid_temporal_days"] = (
            float(days[supported].mean()) if supported.any() else None
        )
        if expected_temporal_days is not None:
            report["expected_temporal_days"] = expected_temporal_days
            report["full_temporal_coverage_cells"] = int(
                (supported & (days >= expected_temporal_days)).sum()
            )
    report["physics_pass"] = report["outside_physical_range_cells"] == 0
    return report
