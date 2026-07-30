"""Numerical core for preserving fine-resolution river paths on a coarse grid."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


# ESRI D8 on a north-to-south raster: (row offset, column offset).
ESRI_D8_OFFSETS = {
    1: (0, 1),
    2: (1, 1),
    4: (1, 0),
    8: (1, -1),
    16: (0, -1),
    32: (-1, -1),
    64: (-1, 0),
    128: (-1, 1),
}


def calculate_time_to_peak(
    distance: np.ndarray,
    slope: np.ndarray,
    slope_floor: float,
    min_tp: float = 1000.0,
) -> np.ndarray:
    """Calculate strict-workflow Kirpich time to peak with a slope floor."""
    if slope_floor <= 0:
        raise ValueError("slope_floor must be positive")
    slope_safe = np.maximum(slope, slope_floor)
    tc = 0.01947 * distance**0.77 / slope_safe**0.385
    tc = np.maximum(tc, min_tp / 60.0)
    duration = np.minimum(0.133 * tc, 0.17 * tc)
    return np.maximum((duration / 2.0 + 0.6 * tc) * 60.0, min_tp)


@dataclass(frozen=True)
class CoarseLink:
    """Result of tracing one fine-grid anchor out of its coarse cell."""

    source_coarse_row: int
    source_coarse_col: int
    target_coarse_row: int
    target_coarse_col: int
    anchor_fine_row: int
    anchor_fine_col: int
    exit_fine_row: int
    exit_fine_col: int
    fine_steps: int
    status: str


def grid_cell_id(row: int, col: int, nlon: int) -> int:
    """Return the one-based row-major routing ID used by the strict workflow."""
    if row < 0 or col < 0 or col >= nlon:
        raise ValueError("grid indices must be non-negative and col < nlon")
    return row * nlon + col + 1


def match_grid_coordinate(
    values: np.ndarray,
    coordinate: float,
    *,
    tolerance: float = 1.0e-6,
) -> int:
    """Match a coordinate to exactly one regularly gridded cell centre."""
    axis = np.asarray(values, dtype=np.float64)
    if axis.ndim != 1 or axis.size == 0:
        raise ValueError("coordinate axis must be a non-empty 1-D array")
    matches = np.flatnonzero(np.isclose(axis, coordinate, atol=tolerance, rtol=0))
    if matches.size != 1:
        raise ValueError(
            f"coordinate {coordinate} matched {matches.size} grid cells"
        )
    return int(matches[0])


def verified_dateline_links(
    latitude: np.ndarray,
    longitude: np.ndarray,
    records: list[dict[str, str]],
    *,
    tolerance: float = 1.0e-6,
) -> list[tuple[int, int, int, int]]:
    """Resolve verified CSV records to source/target row-column links.

    Only records explicitly marked as both periodic-wrap and clear-downhill are
    accepted.  Every accepted link must cross between the first and last
    longitude columns; this prevents an accidental interior edit.
    """
    links: list[tuple[int, int, int, int]] = []
    nlon = len(longitude)
    for record in records:
        if int(record["best_is_periodic_wrap"]) != 1:
            continue
        if int(record["clear_downhill_wrap_candidate"]) != 1:
            continue
        source_row = match_grid_coordinate(
            latitude, float(record["lat"]), tolerance=tolerance
        )
        source_col = match_grid_coordinate(
            longitude, float(record["lon"]), tolerance=tolerance
        )
        target_row = match_grid_coordinate(
            latitude, float(record["best_target_lat"]), tolerance=tolerance
        )
        target_col = match_grid_coordinate(
            longitude, float(record["best_target_lon"]), tolerance=tolerance
        )
        if {source_col, target_col} != {0, nlon - 1}:
            raise ValueError("verified date-line link does not cross edge columns")
        links.append((source_row, source_col, target_row, target_col))
    return links


def select_mainstem_anchor(
    accumulation: np.ndarray,
    *,
    nodata: int | None = None,
) -> tuple[int, int]:
    """Return the local row/column of the largest valid accumulation value."""
    values = np.asarray(accumulation)
    if values.ndim != 2 or values.size == 0:
        raise ValueError("accumulation must be a non-empty 2-D array")
    valid = np.isfinite(values)
    if nodata is not None:
        valid &= values != nodata
    if not valid.any():
        raise ValueError("coarse cell contains no valid accumulation values")
    comparable = np.where(valid, values, -np.inf)
    flat_index = int(np.argmax(comparable))
    return tuple(int(index) for index in np.unravel_index(flat_index, values.shape))


def trace_anchor_to_next_coarse_cell(
    direction: np.ndarray,
    *,
    start_row: int,
    start_col: int,
    factor_y: int,
    factor_x: int,
    periodic_longitude: bool = True,
    nodata: int = 255,
    max_steps: int | None = None,
) -> CoarseLink:
    """Trace a fine D8 path until it first enters another coarse cell.

    A sink remains a self-link. Longitude can wrap periodically; latitude never
    wraps. The function detects fine-grid loops and malformed D8 values.
    """
    flow = np.asarray(direction)
    if flow.ndim != 2:
        raise ValueError("direction must be 2-D")
    if factor_y < 1 or factor_x < 1:
        raise ValueError("coarsening factors must be positive")
    nrows, ncols = flow.shape
    if not (0 <= start_row < nrows and 0 <= start_col < ncols):
        raise IndexError("anchor lies outside direction grid")
    source_row = start_row // factor_y
    source_col = start_col // factor_x
    row, col = start_row, start_col
    visited: set[tuple[int, int]] = set()
    limit = max_steps if max_steps is not None else factor_y * factor_x * 4

    for step in range(limit + 1):
        if (row, col) in visited:
            status = "fine_loop"
            break
        visited.add((row, col))
        code = int(flow[row, col])
        if code == 0:
            status = "sink"
            break
        if code == nodata:
            status = "nodata"
            break
        if code not in ESRI_D8_OFFSETS:
            status = "invalid_direction"
            break
        drow, dcol = ESRI_D8_OFFSETS[code]
        next_row = row + drow
        next_col = col + dcol
        if not (0 <= next_row < nrows):
            status = "latitude_edge"
            break
        if periodic_longitude:
            next_col %= ncols
        elif not (0 <= next_col < ncols):
            status = "longitude_edge"
            break
        row, col = next_row, next_col
        target_row = row // factor_y
        target_col = col // factor_x
        if (target_row, target_col) != (source_row, source_col):
            return CoarseLink(
                source_coarse_row=source_row,
                source_coarse_col=source_col,
                target_coarse_row=target_row,
                target_coarse_col=target_col,
                anchor_fine_row=start_row,
                anchor_fine_col=start_col,
                exit_fine_row=row,
                exit_fine_col=col,
                fine_steps=step + 1,
                status="crossed",
            )
    else:
        status = "step_limit"

    return CoarseLink(
        source_coarse_row=source_row,
        source_coarse_col=source_col,
        target_coarse_row=source_row,
        target_coarse_col=source_col,
        anchor_fine_row=start_row,
        anchor_fine_col=start_col,
        exit_fine_row=row,
        exit_fine_col=col,
        fine_steps=len(visited) - 1,
        status=status,
    )
