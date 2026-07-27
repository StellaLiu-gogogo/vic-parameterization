"""Grid alignment and weighted accumulation for global MODIS mosaics."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


FIVE_MINUTE_DEGREES = 1.0 / 12.0


@dataclass(frozen=True)
class GridOverlap:
    """Contiguous source and destination slices on one aligned axis."""

    source: slice
    destination: slice


def regular_cell_centers(
    lower_edge: float,
    upper_edge: float,
    *,
    resolution: float = FIVE_MINUTE_DEGREES,
) -> np.ndarray:
    """Return ascending regular-grid cell centers between two edges."""
    cells = (upper_edge - lower_edge) / resolution
    count = int(round(cells))
    if count <= 0 or not np.isclose(cells, count, atol=1e-9):
        raise ValueError("Grid bounds must contain a positive whole number of cells")
    return lower_edge + (np.arange(count, dtype="float64") + 0.5) * resolution


def aligned_overlap(
    source_coordinates: np.ndarray,
    target_coordinates: np.ndarray,
    *,
    tolerance: float = 1e-6,
) -> GridOverlap | None:
    """Map an aligned ascending source axis to its in-domain target slice."""
    source = np.asarray(source_coordinates, dtype="float64")
    target = np.asarray(target_coordinates, dtype="float64")
    if source.ndim != 1 or target.ndim != 1 or source.size == 0 or target.size < 2:
        raise ValueError("Source and target coordinates must be non-empty 1-D axes")
    target_step = float(target[1] - target[0])
    if target_step <= 0 or not np.allclose(
        np.diff(target), target_step, rtol=0.0, atol=tolerance
    ):
        raise ValueError("Target coordinates must be ascending and regularly spaced")
    if source.size > 1 and (
        np.any(np.diff(source) <= 0)
        or not np.allclose(np.diff(source), target_step, rtol=0.0, atol=tolerance)
    ):
        raise ValueError("Source coordinates must use the ascending target spacing")

    raw_indices = (source - target[0]) / target_step
    indices = np.rint(raw_indices).astype("int64")
    if not np.allclose(raw_indices, indices, rtol=0.0, atol=tolerance / target_step):
        raise ValueError("Source coordinates are not aligned with the target grid")
    inside = (indices >= 0) & (indices < target.size)
    if not inside.any():
        return None
    positions = np.flatnonzero(inside)
    if positions[-1] - positions[0] + 1 != positions.size:
        raise ValueError("Grid intersection is not contiguous")
    selected = indices[inside]
    if selected[-1] - selected[0] + 1 != selected.size:
        raise ValueError("Mapped target intersection is not contiguous")
    return GridOverlap(
        source=slice(int(positions[0]), int(positions[-1]) + 1),
        destination=slice(int(selected[0]), int(selected[-1]) + 1),
    )


def accumulate_weighted(
    numerator: np.ndarray,
    total_support: np.ndarray,
    max_temporal_days: np.ndarray,
    contribution_count: np.ndarray,
    values: np.ndarray,
    support: np.ndarray,
    temporal_days: np.ndarray,
) -> None:
    """Accumulate one aligned tile block in place using its support."""
    if not (
        numerator.shape
        == total_support.shape
        == max_temporal_days.shape
        == contribution_count.shape
        == values.shape
        == support.shape
        == temporal_days.shape
    ):
        raise ValueError("All accumulation arrays must have the same shape")
    valid = np.isfinite(values) & np.isfinite(support) & (support > 0)
    weights = np.where(valid, support, 0.0)
    numerator += np.where(valid, values, 0.0) * weights
    total_support += weights
    np.maximum(
        max_temporal_days,
        np.where(valid & np.isfinite(temporal_days), temporal_days, 0.0),
        out=max_temporal_days,
    )
    contribution_count += valid.astype(contribution_count.dtype)
