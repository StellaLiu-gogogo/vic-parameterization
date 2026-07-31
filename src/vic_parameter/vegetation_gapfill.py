"""Auditable, class-aware gap filling for VIC vegetation fields."""

from __future__ import annotations

import numpy as np

FLAG_INACTIVE = np.uint8(255)
FLAG_ORIGINAL = np.uint8(0)
FLAG_GRID_CLIMATOLOGY = np.uint8(1)
FLAG_NEIGHBOUR_SAME_CLASS = np.uint8(2)
FLAG_GLOBAL_CLASS_MONTH = np.uint8(3)
FLAG_BARE_RULE = np.uint8(4)
FLAG_UNRESOLVED = np.uint8(5)
FLAG_USABLE_FALLBACK = np.uint8(6)

FLAG_MEANINGS = {
    0: "original_valid_observation",
    1: "same_gridcell_multiyear_same_month_climatology",
    2: "spatial_neighbour_same_vegetation_class_same_month_climatology",
    3: "global_same_vegetation_class_same_month_climatology",
    4: "explicit_bare_soil_physical_rule",
    5: "unresolved",
    6: "original_usable_observation_used_when_strict_missing",
    255: "inactive_vegetation_tile",
}


def valid_physical(values: np.ndarray, limits: tuple[float, float]) -> np.ndarray:
    """Return finite values inside the inclusive physical range."""
    low, high = limits
    if low > high:
        raise ValueError("physical minimum exceeds maximum")
    return np.isfinite(values) & (values >= low) & (values <= high)


def neighbour_same_class_mean(
    climatology: np.ndarray,
    eligible: np.ndarray,
) -> np.ndarray:
    """Mean of the eight adjacent same-class cells; longitude is cyclic."""
    values = np.asarray(climatology, dtype="float64")
    good = np.isfinite(values) & eligible
    total = np.zeros(values.shape, dtype="float64")
    count = np.zeros(values.shape, dtype="uint8")
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if dy == 0 and dx == 0:
                continue
            shifted_values = np.roll(values, dx, axis=1)
            shifted_good = np.roll(good, dx, axis=1)
            if dy:
                shifted_values = np.roll(shifted_values, dy, axis=0)
                shifted_good = np.roll(shifted_good, dy, axis=0)
                # Latitude must not wrap from one pole to the other.
                if dy == 1:
                    shifted_good[0, :] = False
                else:
                    shifted_good[-1, :] = False
            total += np.where(shifted_good, shifted_values, 0.0)
            count += shifted_good
    result = np.full(values.shape, np.nan, dtype="float32")
    np.divide(total, count, out=result, where=count > 0)
    return result


def fill_class_month(
    observed: np.ndarray,
    climatology: np.ndarray,
    active: np.ndarray,
    *,
    limits: tuple[float, float],
    bare_value: float | None = None,
    neighbour_reference: np.ndarray | None = None,
    global_reference: float | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Apply the documented four-level hierarchy to one class/month slice."""
    observed = np.asarray(observed, dtype="float32")
    climatology = np.asarray(climatology, dtype="float32")
    active = np.asarray(active, dtype=bool)
    if observed.shape != climatology.shape or observed.shape != active.shape:
        raise ValueError("observed, climatology, and active shapes differ")

    output = np.full(observed.shape, np.nan, dtype="float32")
    flags = np.full(observed.shape, FLAG_INACTIVE, dtype="uint8")
    if bare_value is not None:
        if not limits[0] <= bare_value <= limits[1]:
            raise ValueError("bare value is outside physical limits")
        output[active] = bare_value
        flags[active] = FLAG_BARE_RULE
        return output, flags

    original_good = active & valid_physical(observed, limits)
    output[original_good] = observed[original_good]
    flags[original_good] = FLAG_ORIGINAL

    missing = active & ~original_good
    climate_good = missing & valid_physical(climatology, limits)
    output[climate_good] = climatology[climate_good]
    flags[climate_good] = FLAG_GRID_CLIMATOLOGY

    neighbour = (
        neighbour_same_class_mean(
            np.where(valid_physical(climatology, limits), climatology, np.nan), active
        )
        if neighbour_reference is None
        else np.asarray(neighbour_reference, dtype="float32")
    )
    missing = active & ~np.isfinite(output)
    neighbour_good = missing & valid_physical(neighbour, limits)
    output[neighbour_good] = neighbour[neighbour_good]
    flags[neighbour_good] = FLAG_NEIGHBOUR_SAME_CLASS

    reference = climatology[active & valid_physical(climatology, limits)]
    missing = active & ~np.isfinite(output)
    fallback = (
        np.float32(np.median(reference))
        if global_reference is None and reference.size
        else global_reference
    )
    if fallback is not None and np.isfinite(fallback):
        # Median is robust to residual outliers and is deterministic.
        output[missing] = np.float32(fallback)
        flags[missing] = FLAG_GLOBAL_CLASS_MONTH
    else:
        flags[missing] = FLAG_UNRESOLVED
    return output, flags
