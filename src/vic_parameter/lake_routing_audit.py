"""Numerical core for relating HydroLAKES cells to coarse routing topology."""

from __future__ import annotations

import numpy as np


PAIR_DTYPE = np.dtype([("lake", "<u4"), ("cell", "<u4")])


def unique_pairs(lake: np.ndarray, cell: np.ndarray) -> np.ndarray:
    """Return sorted unique positive-lake/coarse-cell pairs."""
    lake = np.asarray(lake, dtype=np.uint32)
    cell = np.asarray(cell, dtype=np.uint32)
    if lake.shape != cell.shape:
        raise ValueError("lake and cell arrays differ in shape")
    valid = lake > 0
    pairs = np.empty(int(valid.sum()), dtype=PAIR_DTYPE)
    pairs["lake"] = lake[valid]
    pairs["cell"] = cell[valid]
    return np.unique(pairs)


def audit_lake_pairs(
    pairs: np.ndarray,
    active_coarse_north: np.ndarray,
    routing_id_north: np.ndarray,
    downstream_id_north: np.ndarray,
) -> tuple[np.ndarray, dict]:
    """Classify each lake/coarse-cell pair against strict routing.

    An ``external_outlet`` is a valid non-self downstream target that is not
    one of the same lake's active coarse cells.  A self-link is reported
    separately because VIC-WUR treats it as an outflow point.
    """
    if pairs.dtype != PAIR_DTYPE:
        pairs = np.asarray(pairs, dtype=PAIR_DTYPE)
    active = np.asarray(active_coarse_north, dtype=bool).ravel()
    ids = np.asarray(routing_id_north).ravel()
    downstream = np.asarray(downstream_id_north).ravel()
    if not (active.size == ids.size == downstream.size):
        raise ValueError("routing grids differ in size")
    selected = pairs[active[pairs["cell"]]]
    valid_ids = ids[active]
    order = np.argsort(valid_ids)
    sorted_ids = valid_ids[order]
    active_cells = np.flatnonzero(active)[order]

    result_dtype = np.dtype(
        PAIR_DTYPE.descr
        + [
            ("self_link", "?"),
            ("missing_downstream", "?"),
            ("internal_link", "?"),
            ("external_outlet", "?"),
        ]
    )
    result = np.zeros(selected.size, dtype=result_dtype)
    result["lake"] = selected["lake"]
    result["cell"] = selected["cell"]
    source_ids = ids[selected["cell"]]
    target_ids = downstream[selected["cell"]]
    result["self_link"] = source_ids == target_ids

    positions = np.searchsorted(sorted_ids, target_ids)
    found = positions < sorted_ids.size
    found[found] &= sorted_ids[positions[found]] == target_ids[found]
    result["missing_downstream"] = ~found
    target_cells = np.zeros(selected.size, dtype=np.uint32)
    target_cells[found] = active_cells[positions[found]]

    encoded = (
        result["lake"].astype(np.uint64) * np.uint64(active.size)
        + result["cell"].astype(np.uint64)
    )
    membership = np.sort(encoded)
    target_encoded = (
        result["lake"].astype(np.uint64) * np.uint64(active.size)
        + target_cells.astype(np.uint64)
    )
    target_position = np.searchsorted(membership, target_encoded)
    target_inside = target_position < membership.size
    target_inside[target_inside] &= (
        membership[target_position[target_inside]]
        == target_encoded[target_inside]
    )
    nonself_valid = ~result["self_link"] & found
    result["internal_link"] = nonself_valid & target_inside
    result["external_outlet"] = nonself_valid & ~target_inside
    summary = {
        "lake_cell_pairs": int(result.size),
        "self_link_pairs": int(result["self_link"].sum()),
        "missing_downstream_pairs": int(result["missing_downstream"].sum()),
        "internal_link_pairs": int(result["internal_link"].sum()),
        "external_outlet_pairs": int(result["external_outlet"].sum()),
    }
    return result, summary
