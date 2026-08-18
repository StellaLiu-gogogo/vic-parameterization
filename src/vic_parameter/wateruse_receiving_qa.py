"""Validation of the water-use receiving network against VIC's own requirements.

The central check is :func:`vic_ordering_feasible`, an offline replica of
``wu_set_routing_order`` (``vic_coupled/VIC/vic/plugins/wateruse/src/wu_init.c:172-282``).
VIC aborts with ``"wu_set_routing_order made no progress"`` whenever the
combined dependency graph contains a cycle, so this must pass before a
parameter file is published.
"""

from __future__ import annotations

import numpy as np

from vic_parameter.wateruse_receiving import NO_DOWNSTREAM, RoutingGraph, build_id_lookup


def links_from_fields(
    graph: RoutingGraph,
    receiving: np.ndarray,
    receiving_id_2d: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Recover ``(demander, supplier)`` flat indices from the stored arrays.

    Mirrors ``wu_init.c:89-104``: an entry is only honoured when it is ``> 0``
    and resolves to a cell that carries that ``receiving_id``.
    """
    ids = np.where(np.isfinite(receiving_id_2d), receiving_id_2d, 0).astype(np.int64).ravel()
    lookup = build_id_lookup(ids)

    dem_list, sup_list = [], []
    for level in range(receiving.shape[0]):
        entry = receiving[level].astype(np.int64).ravel()
        pos = np.nonzero(entry > 0)[0]
        if pos.size == 0:
            continue
        val = entry[pos]
        in_range = val < lookup.size
        pos, val = pos[in_range], val[in_range]
        tgt = lookup[val]
        found = tgt >= 0
        dem_list.append(pos[found])
        sup_list.append(tgt[found])

    if not dem_list:
        empty = np.zeros(0, dtype=np.int64)
        return empty, empty
    return np.concatenate(dem_list), np.concatenate(sup_list)


def vic_ordering_feasible(
    graph: RoutingGraph,
    demander: np.ndarray,
    supplier: np.ndarray,
) -> tuple[bool, int, np.ndarray]:
    """Replicate VIC's water-use ordering.

    A cell may be processed once every routing-upstream cell **and** every
    cell it supplies has been processed.  Returns
    ``(feasible, n_ordered, order)`` where ``order`` holds the flat indices in
    processing sequence (truncated if the sort stalls).
    """
    n = graph.cell_id.size
    active_idx = np.nonzero(graph.active)[0]

    indeg = np.zeros(n, dtype=np.int64)
    has_ds = graph.downstream != NO_DOWNSTREAM
    np.add.at(indeg, graph.downstream[has_ds], 1)  # upstream -> downstream
    if demander.size:
        np.add.at(indeg, supplier, 1)  # demander -> supplier

    # reverse adjacency: successors of each cell
    succ_src = np.concatenate([np.nonzero(has_ds)[0], demander])
    succ_dst = np.concatenate([graph.downstream[has_ds], supplier])
    order_by_src = np.argsort(succ_src, kind="stable")
    succ_src, succ_dst = succ_src[order_by_src], succ_dst[order_by_src]
    offsets = np.searchsorted(succ_src, np.arange(n + 1))

    ordered: list[np.ndarray] = []
    frontier = active_idx[indeg[active_idx] == 0]
    total = 0
    while frontier.size:
        ordered.append(frontier)
        total += frontier.size
        starts, ends = offsets[frontier], offsets[frontier + 1]
        counts = ends - starts
        if counts.sum() == 0:
            break
        take = np.repeat(starts, counts) + (
            np.arange(counts.sum()) - np.repeat(np.cumsum(counts) - counts, counts)
        )
        targets = succ_dst[take]
        np.subtract.at(indeg, targets, 1)
        frontier = np.unique(targets[indeg[targets] == 0])

    n_active = int(graph.active.sum())
    order = np.concatenate(ordered) if ordered else np.zeros(0, dtype=np.int64)
    return total == n_active, total, order


def check_network(
    graph: RoutingGraph,
    fields: dict[str, np.ndarray],
    group_2d: np.ndarray | None = None,
) -> dict[str, object]:
    """Run every hard-constraint check and return a structured QA summary."""
    receiving = fields["receiving"]
    nreceiving = fields["Nreceiving"].ravel()
    receiving_id = fields["receiving_id"]

    dem, sup = links_from_fields(graph, receiving, receiving_id)
    n_entries = int((receiving.reshape(receiving.shape[0], -1) > 0).sum())

    counted = np.zeros(graph.cell_id.size, dtype=np.int64)
    if sup.size:
        np.add.at(counted, sup, 1)
    stored = np.where(nreceiving >= 0, nreceiving, 0)

    feasible, n_ordered, order = vic_ordering_feasible(graph, dem, sup)

    # C6: every demander must be ordered before the supplier's downstream cell
    c6_violations = -1
    if feasible and dem.size:
        inverse = np.empty(graph.cell_id.size, dtype=np.int64)
        inverse[order] = np.arange(order.size)
        ds = np.where(graph.downstream == NO_DOWNSTREAM, np.arange(graph.cell_id.size), graph.downstream)
        c6_violations = int((inverse[dem] >= inverse[ds[sup]]).sum())

    pairs = np.unique(np.stack([dem, sup]), axis=1) if dem.size else np.zeros((2, 0), dtype=np.int64)
    summary: dict[str, object] = {
        "n_links_resolved": int(dem.size),
        "n_entries_written": n_entries,
        "n_links_dropped_by_vic": n_entries - int(dem.size),
        "n_levels": int(receiving.shape[0]),
        "max_sources_per_cell": int(
            (receiving.reshape(receiving.shape[0], -1) > 0).sum(axis=0).max(initial=0)
        ),
        "max_Nreceiving": int(stored.max(initial=0)),
        "self_links": int((dem == sup).sum()),
        "duplicate_pairs": int(dem.size - pairs.shape[1]),
        "supplier_inactive": int((~graph.active[sup]).sum()) if sup.size else 0,
        "demander_inactive": int((~graph.active[dem]).sum()) if dem.size else 0,
        "nreceiving_mismatch_cells": int((counted != stored).sum()),
        "receiving_id_matches_routing": bool(
            np.array_equal(
                np.where(graph.active, graph.cell_id, -1).astype(np.int64),
                receiving_id.astype(np.int64).ravel(),
            )
        ),
        "vic_ordering_feasible": bool(feasible),
        "cells_ordered": int(n_ordered),
        "cells_active": int(graph.active.sum()),
        "c6_violations": c6_violations,
    }

    if group_2d is not None and dem.size:
        grp = group_2d.astype(np.int64).ravel()
        summary["cross_group_links"] = int((grp[dem] != grp[sup]).sum())

    summary["passed"] = bool(
        summary["self_links"] == 0
        and summary["duplicate_pairs"] == 0
        and summary["supplier_inactive"] == 0
        and summary["demander_inactive"] == 0
        and summary["nreceiving_mismatch_cells"] == 0
        and summary["receiving_id_matches_routing"]
        and summary["vic_ordering_feasible"]
        and summary["c6_violations"] == 0
        and summary["n_links_dropped_by_vic"] == 0
        and summary.get("cross_group_links", 0) == 0
    )
    return summary
