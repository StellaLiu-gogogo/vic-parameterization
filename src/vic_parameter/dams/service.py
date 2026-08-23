"""Downstream service networks for dams.

A dam services the reach below it for as long as it still supplies a meaningful
share of the flow.  Following the legacy chain, the share at a downstream cell
is the ratio of long-term mean discharge at the dam to that at the cell, and the
walk stops once the ratio falls below ``min_frac``.

Two things the legacy walk did not do, both of which matter to the plugin:

* it marked cells outside the VIC domain mask.  ``dam_init.c`` reads ``service``
  with ``get_scatter_nc_field_int``, which only ever hands the model
  domain-active cells, so such a mark is dropped and the stored ``Nservice`` no
  longer matches what VIC counts -- the "servicing cells were not found"
  warning.  Only mask-active cells are counted here;
* it followed the flow direction without a visited set, so a cyclic direction
  looped until the fraction test happened to fail.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class ServiceNetwork:
    """One dam's service cells, in downstream order.

    ``rows`` / ``cols`` index the 5 arcmin grid; ``fractions`` is the demand
    weight per cell, clipped to 1.  The clip matters where a downstream cell
    carries less mean discharge than the dam cell -- a losing reach, or an
    endorheic sink -- which would otherwise produce a weight above 1 and make
    the plugin over-count that cell's demand.
    """

    rows: np.ndarray
    cols: np.ndarray
    fractions: np.ndarray

    def __len__(self) -> int:
        return int(self.rows.size)


def build_downstream_index(
    downstream_id: np.ndarray, cell_id: np.ndarray, mask: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """Translate the routing file's id-based flow direction into flat indices.

    ``downstream_id`` holds the id of the next cell downstream and ``cell_id``
    each cell's own id -- ``downstream`` and ``downstream_id`` in the 5 arcmin
    routing parameter file.  Returns

    ``id_grid``
        ``cell_id`` as int32 with everything outside ``mask`` set to -1, which
        is what the parameter file's ``id_map`` must contain: VIC only resolves
        ids on active cells, so ids elsewhere are noise that could collide;
    ``next_flat``
        for each cell, the flat index of its downstream neighbour, or -1 at a
        sink or where the id does not resolve.
    """
    id_grid = np.where(np.isfinite(cell_id) & (cell_id > 0), cell_id, -1).astype(np.int32)
    id_grid[~mask] = -1

    ny, nx = id_grid.shape
    max_id = int(id_grid.max())
    lookup = np.full(max_id + 1, -1, dtype=np.int64)
    present = id_grid > 0
    lookup[id_grid[present]] = np.flatnonzero(present.ravel())

    next_flat = np.full(ny * nx, -1, dtype=np.int64)
    has_target = np.isfinite(downstream_id) & (downstream_id > 0)
    target = np.zeros_like(downstream_id, dtype=np.int64)
    target[has_target] = downstream_id[has_target].astype(np.int64)
    resolvable = has_target & (target <= max_id)
    next_flat[np.flatnonzero(resolvable.ravel())] = lookup[target[resolvable]]
    return id_grid, next_flat.reshape(ny, nx)


def trace_service_network(
    row: int,
    col: int,
    discharge: np.ndarray,
    next_flat: np.ndarray,
    mask: np.ndarray,
    *,
    min_frac: float = 0.1,
    max_service: int = 1000,
) -> ServiceNetwork:
    """Walk downstream from ``(row, col)`` and collect the serviced cells.

    The walk stops at the first of: a cell without positive mean discharge, a
    fraction below ``min_frac``, a sink, a cell already visited, or
    ``max_service`` collected cells.  A dam always services at least its own
    cell, so the result is never empty -- ``Nservice = 0`` would leave the
    plugin unable to see any demand for that dam.
    """
    nx = mask.shape[1]
    rows: list[int] = []
    cols: list[int] = []
    fractions: list[float] = []

    base_q = discharge[row, col]
    if np.isfinite(base_q) and base_q > 0:
        current_row, current_col = row, col
        visited: set[tuple[int, int]] = set()
        while len(rows) < max_service:
            if (current_row, current_col) in visited:
                break
            visited.add((current_row, current_col))
            cell_q = discharge[current_row, current_col]
            if not (np.isfinite(cell_q) and cell_q > 0):
                break
            fraction = float(base_q) / float(cell_q)
            if fraction < min_frac:
                break
            if mask[current_row, current_col]:
                rows.append(current_row)
                cols.append(current_col)
                fractions.append(min(fraction, 1.0))
            flat = next_flat[current_row, current_col]
            if flat < 0:
                break
            current_row, current_col = int(flat // nx), int(flat % nx)

    if not rows:
        rows, cols, fractions = [row], [col], [1.0]
    return ServiceNetwork(
        np.asarray(rows, dtype=np.int64),
        np.asarray(cols, dtype=np.int64),
        np.asarray(fractions, dtype=np.float64),
    )


def mean_discharge(values: np.ndarray, fill_value: float | None = None) -> np.ndarray:
    """Time-mean a discharge field, treating a large ``_FillValue`` as missing.

    VIC writes ``9.96921e+36`` for inactive cells.  Only fill values above 1e30
    are honoured, so a NetCDF that already declares ``NaN`` as its fill -- such
    as a cached 2D climatology -- is not silently blanked.
    """
    array = np.asarray(values, dtype=np.float64)
    if fill_value is not None and np.isfinite(fill_value) and float(fill_value) > 1e30:
        array = np.where(array < float(fill_value) * 0.5, array, np.nan)
    if array.ndim == 3:
        with np.errstate(invalid="ignore"):
            array = np.nanmean(array, axis=0)
    return array
