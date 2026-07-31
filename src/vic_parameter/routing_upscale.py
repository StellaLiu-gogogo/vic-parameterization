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


def trace_anchors_vectorized(
    direction: np.ndarray,
    start_rows: np.ndarray,
    start_cols: np.ndarray,
    *,
    factor_y: int,
    factor_x: int,
    periodic_longitude: bool = True,
    nodata: int = 255,
    max_steps: int = 400,
    return_exit: bool = False,
) -> tuple[np.ndarray, ...]:
    """Trace many fine-grid anchors to their first new coarse cell.

    Returns target coarse rows, target coarse columns, step counts and status
    codes. Status codes are 1=crossed, 0=sink/self, 2=nodata,
    3=invalid direction, 4=latitude edge, 5=longitude edge, 6=step limit.
    Terminal paths remain coarse self-links.
    """
    flow = np.asarray(direction)
    rows = np.asarray(start_rows, dtype=np.int64).copy()
    cols = np.asarray(start_cols, dtype=np.int64).copy()
    if flow.ndim != 2 or rows.shape != cols.shape or rows.ndim != 1:
        raise ValueError("direction must be 2-D and starts matching 1-D arrays")
    if factor_y < 1 or factor_x < 1 or max_steps < 1:
        raise ValueError("factors and max_steps must be positive")
    nrows, ncols = flow.shape
    if np.any((rows < 0) | (rows >= nrows) | (cols < 0) | (cols >= ncols)):
        raise IndexError("an anchor lies outside direction grid")

    source_rows = rows // factor_y
    source_cols = cols // factor_x
    target_rows = source_rows.copy()
    target_cols = source_cols.copy()
    steps = np.zeros(rows.size, dtype=np.int16)
    status = np.full(rows.size, 6, dtype=np.int8)
    pending = np.ones(rows.size, dtype=bool)
    row_lookup = np.zeros(129, dtype=np.int8)
    col_lookup = np.zeros(129, dtype=np.int8)
    for code, (drow, dcol) in ESRI_D8_OFFSETS.items():
        row_lookup[code] = drow
        col_lookup[code] = dcol

    for step in range(1, max_steps + 1):
        indices = np.flatnonzero(pending)
        if not indices.size:
            break
        codes = flow[rows[indices], cols[indices]].astype(np.int16)
        sink = codes == 0
        missing = codes == nodata
        valid = np.isin(codes, np.fromiter(ESRI_D8_OFFSETS, dtype=np.int16))
        invalid = ~(sink | missing | valid)
        for terminal, status_code in ((sink, 0), (missing, 2), (invalid, 3)):
            chosen = indices[terminal]
            status[chosen] = status_code
            pending[chosen] = False

        moving = indices[valid]
        if not moving.size:
            continue
        moving_codes = codes[valid]
        drows = row_lookup[moving_codes].astype(np.int64)
        dcols = col_lookup[moving_codes].astype(np.int64)
        next_rows = rows[moving] + drows
        next_cols = cols[moving] + dcols
        bad_lat = (next_rows < 0) | (next_rows >= nrows)
        selected = moving[bad_lat]
        status[selected] = 4
        pending[selected] = False

        remaining = moving[~bad_lat]
        next_rows = next_rows[~bad_lat]
        next_cols = next_cols[~bad_lat]
        if periodic_longitude:
            next_cols %= ncols
        else:
            bad_lon = (next_cols < 0) | (next_cols >= ncols)
            selected = remaining[bad_lon]
            status[selected] = 5
            pending[selected] = False
            remaining = remaining[~bad_lon]
            next_rows = next_rows[~bad_lon]
            next_cols = next_cols[~bad_lon]
        rows[remaining] = next_rows
        cols[remaining] = next_cols
        steps[remaining] = step
        coarse_rows = next_rows // factor_y
        coarse_cols = next_cols // factor_x
        crossed = (coarse_rows != source_rows[remaining]) | (
            coarse_cols != source_cols[remaining]
        )
        selected = remaining[crossed]
        target_rows[selected] = coarse_rows[crossed]
        target_cols[selected] = coarse_cols[crossed]
        status[selected] = 1
        pending[selected] = False
    result = (target_rows, target_cols, steps, status)
    if return_exit:
        return (*result, rows, cols)
    return result
