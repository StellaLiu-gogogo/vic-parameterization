"""Bit-packed activity masks for the 16-class human-impact products."""

from __future__ import annotations

import numpy as np


def pack_class_activity(cv: np.ndarray, threshold: float = 0.0) -> np.ndarray:
    """Pack class-positive flags from ``(class, ...)`` Cv into uint16 bits."""
    values = np.ma.filled(cv, np.nan)
    if values.shape[0] != 16:
        raise ValueError(f"expected 16 vegetation classes, got {values.shape[0]}")
    packed = np.zeros(values.shape[1:], dtype=np.uint16)
    for index in range(16):
        packed |= ((np.isfinite(values[index]) & (values[index] > threshold)).astype(np.uint16) << index)
    return packed


def unpack_class_activity(packed: np.ndarray, class_index: int) -> np.ndarray:
    """Return one zero-based class flag from a bit-packed activity array."""
    if not 0 <= class_index < 16:
        raise ValueError("class_index must be in [0, 15]")
    return (np.asarray(packed, dtype=np.uint16) & np.uint16(1 << class_index)) != 0


def add_union_allocation_placeholders(
    start_cv: np.ndarray,
    union_active: np.ndarray,
    epsilon: float = 1e-12,
) -> np.ndarray:
    """Allocate future tiles while preserving each cell's exact Cv total.

    The current VIC image reader creates ``vidx`` only for parameter ``Cv > 0``.
    A tiny positive value is therefore required for union classes absent in the
    start year.  The inserted total is removed from the largest start-year tile.
    """
    cv = np.asarray(start_cv, dtype=np.float64).copy()
    union = np.asarray(union_active, dtype=bool)
    if cv.shape != union.shape or cv.shape[0] != 16:
        raise ValueError("start_cv and union_active must have shape (16, ...)")
    missing = union & ~(cv > 0)
    inserted = missing.sum(axis=0) * epsilon
    active_cells = union.any(axis=0)
    safe = np.where(np.isfinite(cv), cv, -np.inf)
    largest = np.argmax(safe, axis=0)
    largest_value = np.take_along_axis(cv, largest[None], axis=0)[0]
    if np.any(active_cells & (largest_value <= inserted)):
        raise ValueError("allocation epsilon exceeds available start-year Cv")
    cv[missing] = epsilon
    flat = cv.reshape(16, -1)
    flat_largest = largest.ravel()
    flat_inserted = inserted.ravel()
    columns = np.flatnonzero(active_cells.ravel())
    flat[flat_largest[columns], columns] -= flat_inserted[columns]
    return cv
