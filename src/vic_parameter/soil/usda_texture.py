"""Python port of the archived 1999 USDA texture polygon classifier."""

from __future__ import annotations

import numpy as np


# Evaluation order and polygon vertices reproduce WHAT_TEX.F90. Class IDs
# follow the archived 11-row hydraulic table; silt is geometry-only class 12.
POLYGONS = (
    (5, "silt loam", ((0, 12), (0, 27), (23, 27), (50, 0), (20, 0), (8, 12))),
    (1, "sand", ((85, 0), (90, 10), (100, 0))),
    (8, "silty clay loam", ((0, 27), (0, 40), (20, 40), (20, 27))),
    (4, "loam", ((43, 7), (23, 27), (45, 27), (52, 20), (52, 7))),
    (7, "clay loam", ((20, 27), (20, 40), (45, 40), (45, 27))),
    (3, "sandy loam", ((50, 0), (43, 7), (52, 7), (52, 20), (80, 20), (85, 15), (70, 0))),
    (10, "silty clay", ((0, 40), (0, 60), (20, 40))),
    (6, "sandy clay loam", ((52, 20), (45, 27), (45, 35), (65, 35), (80, 20))),
    (2, "loamy sand", ((70, 0), (85, 15), (90, 10), (85, 0))),
    (11, "clay", ((20, 40), (0, 60), (0, 100), (45, 55), (45, 40))),
    (12, "silt", ((0, 0), (0, 12), (8, 12), (20, 0))),
    (9, "sandy clay", ((45, 35), (45, 55), (65, 35))),
)


def _inside_or_border(x: np.ndarray, y: np.ndarray, vertices: tuple[tuple[int, int], ...]) -> np.ndarray:
    """Direct vectorized port of the archived single-precision INPOLY.F90."""
    x = np.asarray(x, dtype=np.float32)
    y = np.asarray(y, dtype=np.float32)
    inside = np.zeros(x.shape, dtype=bool)
    border = np.zeros(x.shape, dtype=bool)
    x_old, y_old = (np.float32(value) for value in vertices[-1])
    for vertex_x, vertex_y in vertices:
        x_new = np.float32(vertex_x)
        y_new = np.float32(vertex_y)
        if x_new > x_old:
            x1, x2, y1, y2 = x_old, x_new, y_old, y_new
        else:
            x1, x2, y1, y2 = x_new, x_old, y_new, y_old
        cross_left = (y - y1) * (x2 - x1)
        cross_right = (y2 - y1) * (x - x1)
        straddles = ((x_new < x) & (x <= x_old)) | ((x_new >= x) & (x > x_old))
        border_nonvertical = straddles & (cross_left == cross_right)
        crosses_north = straddles & ~border_nonvertical & (
            cross_left < cross_right + np.float32(0.001)
        )
        inside ^= crosses_north
        vertical_or_left = (
            ~straddles
            & ((x_new == x) | (x_old == x))
            & (cross_left == cross_right)
            & (((y_new <= y) & (y <= y_old)) | ((y_new >= y) & (y >= y_old)))
        )
        border |= border_nonvertical | vertical_or_left
        x_old, y_old = x_new, y_new
    return inside | border


def classify_usda_membership(
    sand_percent: np.ndarray | float,
    clay_percent: np.ndarray | float,
) -> np.ndarray:
    """Return boolean membership in archived classes 1..12, including borders."""
    sand, clay = np.broadcast_arrays(
        np.asarray(sand_percent, dtype=np.float64),
        np.asarray(clay_percent, dtype=np.float64),
    )
    membership = np.zeros(sand.shape + (12,), dtype=bool)
    valid = np.isfinite(sand) & np.isfinite(clay) & (sand > 0) & (clay > 0)
    for class_id, _name, vertices in POLYGONS:
        membership[..., class_id - 1] = valid & _inside_or_border(sand, clay, vertices)
    return membership


def membership_labels(membership: np.ndarray) -> np.ndarray:
    """Render slash-separated labels in the archived Fortran evaluation order."""
    values = np.asarray(membership, dtype=bool)
    if values.shape[-1] != 12:
        raise ValueError("Membership array must end with 12 USDA classes")
    labels = np.full(values.shape[:-1], "unknown texture", dtype=object)
    for index in np.ndindex(labels.shape):
        names = [name for class_id, name, _vertices in POLYGONS if values[index + (class_id - 1,)]]
        if names:
            labels[index] = "/".join(names)
    return labels
