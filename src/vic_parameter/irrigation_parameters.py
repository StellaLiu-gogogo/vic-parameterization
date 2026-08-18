"""Validation of the VIC irrigation parameter file.

The efficiency convention is the trap here.  VIC consumes
``irrigation_efficiency`` twice and both uses require a value in (0, 1]:

* ``irr_use.c:95``  ``demand *= (1 / efficiency)`` -- withdrawal exceeds the crop
  requirement only when efficiency is below one;
* ``irr_use.c:103`` ``wu_force[...].consumption_frac = efficiency``, and
  ``wu_run_local.c:292`` then computes
  ``returned = withdrawn * (1 - consumption_frac)``.

Values above one make the model withdraw less than the crop needs *and* produce
negative return flow, and VIC reports neither: a ten-day global A/B run showed
``OUT_WATER_ERROR`` identical between a run with values of 1.389-4.348 and one
with their reciprocals, while the former returned negative flow in 415,091
cells.  The convention was frozen to (0, 1] on 2026-08-18, so this module makes
it a check rather than a note in a document.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

#: VIC reads these from IRRIGATION_PARAMETERS; ``irrigation_offset`` is only
#: required when OFFSET_IRRIGATION is enabled.
REQUIRED_VARIABLES = ("groundwater_fraction", "irrigation_efficiency", "veg_class", "paddy")
REQUIRED_DIMENSION = "irr_class"

EFFICIENCY_RANGE = (0.0, 1.0)
FRACTION_RANGE = (0.0, 1.0)


@dataclass
class ValidationResult:
    passed: bool
    checks: dict[str, bool] = field(default_factory=dict)
    details: dict[str, object] = field(default_factory=dict)


def _finite(values: np.ndarray, fill: float | None) -> np.ndarray:
    ok = np.isfinite(values)
    if fill is not None:
        ok &= values != fill
    return values[ok]


def validate_efficiency(values: np.ndarray, fill: float | None = None) -> dict[str, object]:
    """Check that irrigation efficiency respects the (0, 1] convention.

    A value above one is the reciprocal convention (withdrawal per unit
    requirement) and must be inverted before use.
    """
    valid = _finite(np.asarray(values, dtype=float), fill)
    low, high = EFFICIENCY_RANGE
    above = int((valid > high).sum())
    report = {
        "count": int(valid.size),
        "min": float(valid.min()) if valid.size else None,
        "max": float(valid.max()) if valid.size else None,
        "mean": float(valid.mean()) if valid.size else None,
        "cells_above_one": above,
        "cells_not_positive": int((valid <= low).sum()),
        "in_convention": bool(valid.size and above == 0 and (valid > low).all()),
    }
    if above:
        report["diagnosis"] = (
            "values exceed 1, which is the reciprocal convention (withdrawal per unit "
            "requirement); invert before use or VIC will withdraw less than required "
            "and produce negative return flow"
        )
    return report


def validate_fraction(values: np.ndarray, fill: float | None = None) -> dict[str, object]:
    """Check that a fraction stays inside [0, 1]."""
    valid = _finite(np.asarray(values, dtype=float), fill)
    low, high = FRACTION_RANGE
    return {
        "count": int(valid.size),
        "min": float(valid.min()) if valid.size else None,
        "max": float(valid.max()) if valid.size else None,
        "outside_unit_interval": int(((valid < low) | (valid > high)).sum()),
        "in_range": bool(valid.size and ((valid >= low) & (valid <= high)).all()),
    }


def validate_dataset(ds) -> ValidationResult:
    """Validate an opened irrigation parameter dataset against the VIC contract."""
    checks: dict[str, bool] = {}
    details: dict[str, object] = {}

    checks["has_irr_class_dimension"] = REQUIRED_DIMENSION in ds.sizes
    for name in REQUIRED_VARIABLES:
        checks[f"has_{name}"] = name in ds.variables

    if checks.get("has_irrigation_efficiency"):
        var = ds["irrigation_efficiency"]
        report = validate_efficiency(var.values, var.attrs.get("_FillValue"))
        details["irrigation_efficiency"] = report
        checks["efficiency_in_unit_interval"] = bool(report["in_convention"])

    if checks.get("has_groundwater_fraction"):
        var = ds["groundwater_fraction"]
        report = validate_fraction(var.values, var.attrs.get("_FillValue"))
        details["groundwater_fraction"] = report
        checks["groundwater_fraction_in_range"] = bool(report["in_range"])

    if checks.get("has_paddy") and checks.get("has_veg_class"):
        paddy = np.asarray(ds["paddy"].values)
        details["paddy_values"] = paddy.tolist()
        details["veg_class_values"] = np.asarray(ds["veg_class"].values).tolist()
        checks["paddy_is_binary"] = bool(np.isin(paddy[paddy >= 0], (0, 1)).all())

    return ValidationResult(passed=all(checks.values()), checks=checks, details=details)
