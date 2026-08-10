"""Cosby soil hydraulic transfer functions and vertical remapping."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class CosbyParameters:
    """Continuous Cosby transfer coefficients used by the audited MPR route."""

    b_intercept: float = 3.10
    b_clay: float = 0.157
    b_sand: float = -0.003
    ksat_intercept: float = -0.6
    ksat_sand: float = 0.0126
    ksat_clay: float = -0.0064
    ksat_inch_hour_to_mm_day: float = 612.0
    theta_s_intercept: float = 50.5
    theta_s_sand: float = -0.142
    theta_s_clay: float = -0.037
    phi_s_intercept: float = 1.54
    phi_s_sand: float = -0.0095
    phi_s_silt: float = 0.0063
    cm_water_to_kpa: float = 0.0980665
    field_capacity_kpa: float = 33.0
    wilting_point_kpa: float = 1600.0
    residual_pressure_kpa: float = 1_000_000.0
    bubble_intercept: float = 4.3
    bubble_expt: float = 0.32


def _as_float_array(value: np.ndarray | float) -> np.ndarray:
    return np.asarray(value, dtype=np.float64)


def continuous_cosby_1984(
    sand_percent: np.ndarray | float,
    silt_percent: np.ndarray | float,
    clay_percent: np.ndarray | float,
    *,
    parameters: CosbyParameters = CosbyParameters(),
    closure_tolerance: float = 1.0,
) -> dict[str, np.ndarray]:
    """Calculate the continuous Cosby fields used in the MPR configuration.

    Inputs are mass percentages. This is not the historical USDA texture-class
    lookup route; callers must not use it under a legacy-lookup product ID.
    """
    sand = _as_float_array(sand_percent)
    silt = _as_float_array(silt_percent)
    clay = _as_float_array(clay_percent)
    sand, silt, clay = np.broadcast_arrays(sand, silt, clay)

    finite = np.isfinite(sand) & np.isfinite(silt) & np.isfinite(clay)
    if np.any(finite & ((sand < 0) | (silt < 0) | (clay < 0))):
        raise ValueError("Texture percentages must be non-negative")
    total = sand + silt + clay
    if np.any(finite & (np.abs(total - 100.0) > closure_tolerance)):
        raise ValueError("Sand+silt+clay must close to 100 percent")

    p = parameters
    b = p.b_intercept + p.b_clay * clay + p.b_sand * sand
    ksat = p.ksat_inch_hour_to_mm_day * 10.0 ** (
        p.ksat_intercept + p.ksat_sand * sand + p.ksat_clay * clay
    )
    theta_s = (
        p.theta_s_intercept + p.theta_s_sand * sand + p.theta_s_clay * clay
    ) / 100.0
    phi_s = p.cm_water_to_kpa * 10.0 ** (
        p.phi_s_intercept + p.phi_s_sand * sand + p.phi_s_silt * silt
    )

    # Campbell/Cosby retention decreases with increasing suction.
    theta_fc = theta_s * (p.field_capacity_kpa / phi_s) ** (-1.0 / b)
    theta_wp = theta_s * (p.wilting_point_kpa / phi_s) ** (-1.0 / b)
    resid_moist = theta_s * (p.residual_pressure_kpa / phi_s) ** (-1.0 / b)
    expt = 2.0 * b + 3.0
    bubble = p.bubble_intercept + p.bubble_expt * expt

    invalid = ~finite
    result = {
        "cosby_b": b,
        "expt": expt,
        "Ksat": ksat,
        "porosity": theta_s,
        "phi_s": phi_s,
        "theta_fc": theta_fc,
        "theta_wp": theta_wp,
        "resid_moist": resid_moist,
        "bubble": bubble,
        "quartz": sand / 100.0,
    }
    return {name: np.where(invalid, np.nan, values) for name, values in result.items()}


def overlap_weights(
    source_bounds_m: np.ndarray,
    target_bounds_m: np.ndarray,
) -> np.ndarray:
    """Return target-by-source vertical overlap thicknesses in metres."""
    source = np.asarray(source_bounds_m, dtype=np.float64)
    target = np.asarray(target_bounds_m, dtype=np.float64)
    if source.ndim != 1 or target.ndim != 1:
        raise ValueError("Depth bounds must be one-dimensional")
    if source.size < 2 or target.size < 2:
        raise ValueError("Depth bounds must contain at least two edges")
    if np.any(np.diff(source) <= 0) or np.any(np.diff(target) <= 0):
        raise ValueError("Depth bounds must be strictly increasing")
    lower = np.maximum(target[:-1, None], source[None, :-1])
    upper = np.minimum(target[1:, None], source[None, 1:])
    return np.maximum(upper - lower, 0.0)


def remap_depth_intervals(
    values: np.ndarray,
    source_bounds_m: np.ndarray,
    target_bounds_m: np.ndarray,
    *,
    axis: int = 0,
) -> np.ndarray:
    """Remap interval means using valid-thickness weighted arithmetic means."""
    data = np.asarray(values, dtype=np.float64)
    weights = overlap_weights(source_bounds_m, target_bounds_m)
    data = np.moveaxis(data, axis, 0)
    if data.shape[0] != weights.shape[1]:
        raise ValueError("Source depth dimension does not match source bounds")

    expanded = data[None, ...]
    weight_shape = weights.shape + (1,) * (data.ndim - 1)
    effective = weights.reshape(weight_shape) * np.isfinite(expanded)
    numerator = np.nansum(expanded * effective, axis=1)
    denominator = np.sum(effective, axis=1)
    result = np.divide(
        numerator,
        denominator,
        out=np.full_like(numerator, np.nan),
        where=denominator > 0,
    )
    return np.moveaxis(result, 0, axis)
