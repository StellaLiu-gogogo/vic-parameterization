"""Read-only utilities for archived IDRISI ASCII soil surfaces."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
import re

import numpy as np


@dataclass(frozen=True)
class IdrisiGrid:
    rows: int
    columns: int
    min_x: float
    max_x: float
    min_y: float
    max_y: float

    @property
    def resolution_x(self) -> float:
        return (self.max_x - self.min_x) / self.columns

    @property
    def resolution_y(self) -> float:
        return (self.max_y - self.min_y) / self.rows


def parse_idrisi_doc(text: str) -> IdrisiGrid:
    """Parse the grid fields needed from a SoilData ``.doc`` file."""
    fields: dict[str, str] = {}
    for line in text.splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            fields[re.sub(r"\s+", " ", key.strip().lower())] = value.strip()
    required = ("columns", "rows", "min. x", "max. x", "min. y", "max. y")
    missing = [name for name in required if name not in fields]
    if missing:
        raise ValueError(f"Missing IDRISI document fields: {missing}")
    return IdrisiGrid(
        rows=int(fields["rows"]),
        columns=int(fields["columns"]),
        min_x=float(fields["min. x"]),
        max_x=float(fields["max. x"]),
        min_y=float(fields["min. y"]),
        max_y=float(fields["max. y"]),
    )


def target_crop_rows_north_to_south(
    grid: IdrisiGrid,
    *,
    target_min_y: float = -56.0,
    target_max_y: float = 84.0,
) -> slice:
    """Return source rows for a target sharing the source's northern edge."""
    if not np.isclose(grid.max_y, target_max_y):
        raise ValueError("Target and source northern edges differ")
    offset = (target_min_y - grid.min_y) / grid.resolution_y
    rows_to_remove_south = int(round(offset))
    if not np.isclose(offset, rows_to_remove_south):
        raise ValueError("Target southern edge is not aligned to source rows")
    return slice(0, grid.rows - rows_to_remove_south)


def read_ascii_surface_window(
    lines: Iterable[str],
    *,
    source_shape: tuple[int, int],
    row_slice: slice,
    column_slice: slice,
    flip_latitude: bool = True,
) -> np.ndarray:
    """Read a row-major, one-value-per-line window without loading the globe."""
    rows, columns = source_shape
    row_start, row_stop, row_step = row_slice.indices(rows)
    col_start, col_stop, col_step = column_slice.indices(columns)
    if row_step != 1 or col_step != 1:
        raise ValueError("Only contiguous forward slices are supported")
    output = np.empty((row_stop - row_start, col_stop - col_start), dtype=np.float64)
    expected = rows * columns
    seen = 0
    for flat_index, line in enumerate(lines):
        if flat_index >= expected:
            raise ValueError("Surface contains more values than declared")
        row, column = divmod(flat_index, columns)
        if row_start <= row < row_stop and col_start <= column < col_stop:
            output[row - row_start, column - col_start] = float(line)
        seen += 1
    if seen != expected:
        raise ValueError(f"Surface contains {seen} values, expected {expected}")
    return output[::-1] if flip_latitude else output
