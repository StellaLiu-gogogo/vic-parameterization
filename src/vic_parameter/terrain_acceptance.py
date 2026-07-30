"""Numerical helpers for global snow-band and terrain acceptance."""

from __future__ import annotations

import numpy as np


def coordinate_indices(source: np.ndarray, target: np.ndarray) -> np.ndarray:
    """Return source indices matching every target coordinate exactly enough."""
    source = np.asarray(source, dtype=np.float64)
    target = np.asarray(target, dtype=np.float64)
    if source.ndim != 1 or target.ndim != 1:
        raise ValueError("coordinates must be one-dimensional")
    indices = np.searchsorted(source, target)
    if np.any(indices >= source.size) or not np.allclose(
        source[indices], target, rtol=0.0, atol=1e-10
    ):
        raise ValueError("target coordinates are not a subset of source coordinates")
    return indices


def boundary_active_cells(active: np.ndarray) -> np.ndarray:
    """Identify active cells touching an inactive cell in an 8-cell neighborhood.

    Longitude is periodic; latitude is not. This avoids falsely classifying
    active cells beside the date line as land-mask boundary cells.
    """
    active = np.asarray(active, dtype=bool)
    if active.ndim != 2:
        raise ValueError("active mask must be two-dimensional")
    all_neighbors_active = np.ones_like(active)
    for row_offset in (-1, 0, 1):
        for col_offset in (-1, 0, 1):
            if row_offset == 0 and col_offset == 0:
                continue
            neighbor = np.roll(active, col_offset, axis=1)
            if row_offset == -1:
                neighbor = np.vstack(
                    (np.zeros((1, active.shape[1]), dtype=bool), neighbor[:-1])
                )
            elif row_offset == 1:
                neighbor = np.vstack(
                    (neighbor[1:], np.zeros((1, active.shape[1]), dtype=bool))
                )
            all_neighbors_active &= neighbor
    return active & ~all_neighbors_active


def difference_statistics(
    candidate: np.ndarray,
    reference: np.ndarray,
    valid: np.ndarray,
) -> dict[str, float | int]:
    """Summarize candidate-minus-reference values on a shared valid mask."""
    candidate = np.ma.asarray(candidate)
    reference = np.ma.asarray(reference)
    valid = np.asarray(valid, dtype=bool)
    candidate_values = candidate.astype(np.float64).filled(np.nan)
    reference_values = reference.astype(np.float64).filled(np.nan)
    shared = (
        valid
        & ~np.ma.getmaskarray(candidate)
        & ~np.ma.getmaskarray(reference)
        & np.isfinite(candidate_values)
        & np.isfinite(reference_values)
    )
    delta = (candidate_values - reference_values)[shared]
    if delta.size == 0:
        raise ValueError("no shared valid cells")
    absolute = np.abs(delta)
    return {
        "shared_cells": int(delta.size),
        "different_cells_exact": int(np.count_nonzero(delta != 0)),
        "different_cells_gt_1e-5": int(np.count_nonzero(absolute > 1e-5)),
        "mean_difference": float(delta.mean()),
        "rmse": float(np.sqrt(np.mean(delta * delta))),
        "max_absolute_difference": float(absolute.max()),
        "absolute_difference_p50": float(np.quantile(absolute, 0.50)),
        "absolute_difference_p95": float(np.quantile(absolute, 0.95)),
        "absolute_difference_p99": float(np.quantile(absolute, 0.99)),
    }
