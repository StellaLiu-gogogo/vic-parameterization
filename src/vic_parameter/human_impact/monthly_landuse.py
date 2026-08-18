"""Monthly crop-to-barren sensitivity transformations for Version A."""

from __future__ import annotations

import numpy as np


RAINFED = 11
URBAN = 12
IRRIGATED_NONPADDY = 13
IRRIGATED_PADDY = 14
BARREN = 15
SNAPSHOT_YEARS = (2000, 2005, 2010, 2015, 2020)
FALLOW_TOLERANCE = 1e-12


def snapshot_bracket(
    year: int, snapshot_years: tuple[int, ...] = SNAPSHOT_YEARS
) -> tuple[int, int, float, str]:
    """Return snapshot anchors and linear weight for a calendar year."""
    if tuple(sorted(set(snapshot_years))) != snapshot_years or not snapshot_years:
        raise ValueError("snapshot_years must be unique and increasing")
    if year <= snapshot_years[0]:
        anchor = snapshot_years[0]
        return anchor, anchor, 0.0, f"hold_{anchor}"
    if year >= snapshot_years[-1]:
        anchor = snapshot_years[-1]
        return anchor, anchor, 0.0, f"hold_{anchor}"
    for lower, upper in zip(snapshot_years[:-1], snapshot_years[1:]):
        if lower <= year <= upper:
            weight = (year - lower) / (upper - lower)
            return lower, upper, weight, f"linear_{lower}_{upper}_weight_{weight:.2f}"
    raise AssertionError("unreachable snapshot interval")


def crop_to_barren_monthly_cv(
    annual_cv: np.ndarray,
    monthly_rf: np.ndarray,
    monthly_ir: np.ndarray,
    monthly_paddy: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Transfer seasonally inactive crop coverage to class-16 barren.

    MIRCA irrigated area includes paddy. Monthly crop components are scaled by
    the maximum simultaneous growing area so that peak-month crop coverage
    equals the reconciled annual crop envelope. Where MIRCA has no annual
    monthly support, the annual crop composition is retained unchanged.
    """
    cv = np.asarray(annual_cv, dtype=np.float64)
    rf = np.asarray(monthly_rf, dtype=np.float64)
    irrigated = np.asarray(monthly_ir, dtype=np.float64)
    paddy = np.asarray(monthly_paddy, dtype=np.float64)
    if cv.ndim < 2 or cv.shape[0] != 16:
        raise ValueError("annual_cv must have shape (16, ...)")
    expected = (12, *cv.shape[1:])
    if rf.shape != expected or irrigated.shape != expected or paddy.shape != expected:
        raise ValueError(f"monthly MIRCA arrays must have shape {expected}")
    if np.any(~np.isfinite(cv)) or np.any(cv < 0):
        raise ValueError("annual_cv must be finite and nonnegative")
    if any(np.any(~np.isfinite(values)) or np.any(values < 0) for values in (rf, irrigated, paddy)):
        raise ValueError("monthly MIRCA areas must be finite and nonnegative")
    tolerance = 1e-8
    if np.any(paddy > irrigated + tolerance):
        raise ValueError("monthly paddy area cannot exceed total irrigated area")
    closure = cv.sum(axis=0)
    if np.any(np.abs(closure - 1) > 2e-6):
        raise ValueError("annual_cv must close to one")

    crop_envelope = cv[[RAINFED, IRRIGATED_NONPADDY, IRRIGATED_PADDY]].sum(axis=0)
    nonpaddy = np.maximum(irrigated - paddy, 0)
    simultaneous = rf + irrigated
    peak = simultaneous.max(axis=0)
    support = peak > 0

    output = np.repeat(cv[np.newaxis, ...], 12, axis=0)
    scale = np.zeros_like(peak)
    np.divide(crop_envelope, peak, out=scale, where=support)
    output[:, RAINFED] = np.where(support, rf * scale, cv[RAINFED])
    output[:, IRRIGATED_NONPADDY] = np.where(
        support, nonpaddy * scale, cv[IRRIGATED_NONPADDY]
    )
    output[:, IRRIGATED_PADDY] = np.where(
        support, paddy * scale, cv[IRRIGATED_PADDY]
    )
    active_crop = output[:, [RAINFED, IRRIGATED_NONPADDY, IRRIGATED_PADDY]].sum(axis=1)
    fallow = crop_envelope[np.newaxis, ...] - active_crop
    fallow = np.maximum(fallow, 0)
    numerical_zero = fallow <= FALLOW_TOLERANCE
    if np.any(numerical_zero):
        # Restore the tiny round-off residual to the dominant annual crop tile.
        crop_classes = (RAINFED, IRRIGATED_NONPADDY, IRRIGATED_PADDY)
        dominant = np.argmax(cv[list(crop_classes)], axis=0)
        for local_index, class_index in enumerate(crop_classes):
            restore = numerical_zero & (dominant[np.newaxis, ...] == local_index)
            output[:, class_index] = np.where(
                restore, output[:, class_index] + fallow, output[:, class_index]
            )
        fallow[numerical_zero] = 0
    output[:, BARREN] = cv[BARREN][np.newaxis, ...] + fallow

    if np.any(np.abs(output.sum(axis=1) - 1) > 2e-6):
        raise RuntimeError("monthly crop-to-barren transformation broke Cv closure")
    return output.astype(np.float32), fallow.astype(np.float32)
