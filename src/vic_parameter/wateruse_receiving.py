"""Remote-withdrawal receiving network for the VIC water-use plugin.

File semantics (verified against ``vic_coupled/VIC/vic/plugins/wateruse``)::

    receiving[k, y, x]  ID of the k-th *supplying* cell of cell (y, x)
                        ("who do I take water from"), 0 where unused
    Nreceiving[y, x]    number of cells that take water *from* (y, x)
    receiving_id[y, x]  global 1-based linear ID, equal to the routing
                        ``downstream_id`` field

``wu_init.c:89-106`` reads entry ``k`` at cell ``i``, looks up the cell ``j``
whose ``receiving_id`` matches, and appends ``i`` to ``wu_con[j].receiving``.
``wu_remote.c:163-165`` then treats ``wu_con[iCell].receiving`` as the cells
served by ``iCell``.  The two variables therefore describe opposite roles.

Acyclicity is guaranteed by a topological potential rather than by elevation.
Elevation does not work: 16.6% of the routing edges in the current official
product run uphill in the VIC ``elev`` field, which is what forced the legacy
network to be patched by hand.  Upstream accumulated area, by contrast,
increases strictly along every routing edge (each cell adds its own area), so
emitting a link only when ``acc(supplier) > acc(demander)`` makes the combined
dependency graph a DAG by construction (see ``wu_set_routing_order`` in
``wu_init.c:172-282``).  The same quantity carries the physical meaning we
want -- the supplier must be a materially larger river -- so one criterion
serves both purposes.

``ford``, the longest upstream chain length, is retained as a diagnostic and
for ordering delta cells relative to their basin outlet.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

EARTH_RADIUS_KM = 6371.0088
NO_DOWNSTREAM = -1


@dataclass
class RoutingGraph:
    """Flattened routing topology on the official 5-arcmin grid."""

    shape: tuple[int, int]
    cell_id: np.ndarray  # (ny*nx,) int64, 1-based id, <=0 where inactive
    downstream: np.ndarray  # (ny*nx,) int64 flat index, NO_DOWNSTREAM if terminal
    cell_area: np.ndarray  # (ny*nx,) float64 [m2], 0 where inactive
    lat: np.ndarray  # (ny,) float64
    lon: np.ndarray  # (nx,) float64
    active: np.ndarray = field(init=False)  # (ny*nx,) bool

    def __post_init__(self) -> None:
        self.active = self.cell_id > 0


def build_id_lookup(cell_id: np.ndarray) -> np.ndarray:
    """Return ``id -> flat index`` lookup; -1 for unused ids."""
    max_id = int(cell_id.max()) if cell_id.size else 0
    lookup = np.full(max_id + 1, -1, dtype=np.int64)
    valid = cell_id > 0
    lookup[cell_id[valid]] = np.nonzero(valid)[0]
    return lookup


def routing_graph_from_fields(
    cell_id_2d: np.ndarray,
    downstream_id_2d: np.ndarray,
    cell_area_2d: np.ndarray,
    lat: np.ndarray,
    lon: np.ndarray,
) -> RoutingGraph:
    """Build a :class:`RoutingGraph` from the official routing variables.

    ``downstream_id_2d`` holds the *target* cell id (the routing ``downstream``
    variable), while ``cell_id_2d`` holds each cell's own id (the routing
    ``downstream_id`` variable).  Self-references and ids that do not resolve
    to an active cell are treated as terminal.
    """
    shape = cell_id_2d.shape
    cell_id = np.where(np.isfinite(cell_id_2d), cell_id_2d, 0).astype(np.int64).ravel()
    lookup = build_id_lookup(cell_id)

    target_id = np.where(np.isfinite(downstream_id_2d), downstream_id_2d, 0)
    target_id = target_id.astype(np.int64).ravel()
    in_range = (target_id > 0) & (target_id < lookup.size)
    downstream = np.full(cell_id.size, NO_DOWNSTREAM, dtype=np.int64)
    downstream[in_range] = lookup[target_id[in_range]]
    self_ref = downstream == np.arange(cell_id.size)
    downstream[self_ref] = NO_DOWNSTREAM
    downstream[~(cell_id > 0)] = NO_DOWNSTREAM

    area = np.where(np.isfinite(cell_area_2d), cell_area_2d, 0.0).astype(np.float64)
    return RoutingGraph(shape, cell_id, downstream, area.ravel(), lat, lon)


def flow_order_and_accumulation(graph: RoutingGraph) -> tuple[np.ndarray, np.ndarray]:
    """Return ``(ford, accumulated_area)``.

    ``ford[c]`` is the longest upstream chain length ending at ``c``; it is 0
    for headwaters and strictly increases along every routing edge, which is
    exactly the property the receiving network relies on.  ``accumulated_area``
    is the total upstream cell area including the cell itself [m2].

    Raises ``ValueError`` if the routing graph contains a cycle, because VIC
    itself would then be unable to build a routing order.
    """
    n = graph.cell_id.size
    ford = np.zeros(n, dtype=np.int64)
    acc = graph.cell_area.copy()

    has_ds = graph.downstream != NO_DOWNSTREAM
    indeg = np.zeros(n, dtype=np.int64)
    np.add.at(indeg, graph.downstream[has_ds], 1)

    frontier = np.nonzero(graph.active & (indeg == 0))[0]
    processed = 0
    while frontier.size:
        processed += frontier.size
        nxt = graph.downstream[frontier]
        keep = nxt != NO_DOWNSTREAM
        src, dst = frontier[keep], nxt[keep]
        # np.maximum.at / np.add.at handle repeated targets correctly
        np.maximum.at(ford, dst, ford[src] + 1)
        np.add.at(acc, dst, acc[src])
        np.subtract.at(indeg, dst, 1)
        frontier = np.unique(dst[indeg[dst] == 0])

    n_active = int(graph.active.sum())
    if processed != n_active:
        raise ValueError(
            f"routing graph is not acyclic: ordered {processed} of {n_active} active cells"
        )
    return ford, acc


def downstream_traces(graph: RoutingGraph, n_steps: int) -> np.ndarray:
    """Return ``(ncells, n_steps)`` flat indices of the downstream path.

    Row ``c`` lists the cells reached after 1..``n_steps`` routing steps from
    ``c``; padded with ``NO_DOWNSTREAM`` once the terminal cell is reached.
    Used to exclude pairs that already share a direct hydraulic connection.
    """
    n = graph.cell_id.size
    trace = np.full((n, n_steps), NO_DOWNSTREAM, dtype=np.int32)
    current = graph.downstream.copy()
    for step in range(n_steps):
        trace[:, step] = current
        alive = current != NO_DOWNSTREAM
        nxt = np.full(n, NO_DOWNSTREAM, dtype=np.int64)
        nxt[alive] = graph.downstream[current[alive]]
        current = nxt
    return trace


def great_circle_km(lat1: np.ndarray, lon1: np.ndarray, lat2: np.ndarray, lon2: np.ndarray) -> np.ndarray:
    """Haversine distance in km; inputs in degrees."""
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dp = p2 - p1
    dl = np.radians(lon2 - lon1)
    a = np.sin(dp / 2.0) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2.0) ** 2
    return 2.0 * EARTH_RADIUS_KM * np.arcsin(np.sqrt(np.clip(a, 0.0, 1.0)))


@dataclass
class ReceivingConfig:
    """Frozen generation parameters (see docs/decisions.md 2026-08-14)."""

    search_radius: int = 3
    max_distance_km: float = 50.0
    min_area_ratio: float = 5.0
    max_sources: int = 5
    path_exclusion_steps: int = 16


def candidate_links(
    graph: RoutingGraph,
    ford: np.ndarray,
    acc: np.ndarray,
    config: ReceivingConfig,
    demander_mask: np.ndarray | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Enumerate admissible ``(demander, supplier)`` links.

    Returns ``(demander, supplier, distance_km, supplier_acc)`` as flat arrays.
    Longitude wraps at the dateline; latitude does not.  ``demander_mask``
    restricts which cells may demand water and exists so a regional pilot can
    reuse the globally computed ``ford``/``acc`` without altering the result
    for the cells it covers.
    """
    ny, nx = graph.shape
    trace = downstream_traces(graph, config.path_exclusion_steps)

    flat = np.arange(graph.cell_id.size, dtype=np.int64)
    row, col = np.divmod(flat, nx)
    lat_c = graph.lat[row]
    lon_c = graph.lon[col]
    eligible = graph.active if demander_mask is None else (graph.active & demander_mask.ravel())

    demanders: list[np.ndarray] = []
    suppliers: list[np.ndarray] = []
    distances: list[np.ndarray] = []

    r = config.search_radius
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            if dy == 0 and dx == 0:
                continue
            srow = row + dy
            scol = (col + dx) % nx  # periodic in longitude
            inside = (srow >= 0) & (srow < ny)
            cand = np.full(flat.size, -1, dtype=np.int64)
            cand[inside] = srow[inside] * nx + scol[inside]

            ok = inside & eligible & (cand >= 0)
            ok &= np.where(ok, graph.active[np.maximum(cand, 0)], False)
            if not ok.any():
                continue

            d = np.nonzero(ok)[0]
            s = cand[d]

            # Topological potential (see module docstring): accumulated area
            # increases strictly along every routing edge, so demanding
            # acc[supplier] > acc[demander] makes the dependency graph a DAG.
            # With min_area_ratio > 1 the "substantially larger river"
            # criterion already implies it; the strict test is kept explicit
            # so the guarantee does not silently depend on the configuration.
            keep = acc[s] > acc[d]
            keep &= acc[s] >= config.min_area_ratio * acc[d]
            if not keep.any():
                continue
            d, s = d[keep], s[keep]

            # exclude pairs with a direct hydraulic connection either way
            connected = np.zeros(d.size, dtype=bool)
            for step in range(config.path_exclusion_steps):
                connected |= trace[d, step] == s
                connected |= trace[s, step] == d
            d, s = d[~connected], s[~connected]
            if not d.size:
                continue

            dist = great_circle_km(lat_c[d], lon_c[d], lat_c[s], lon_c[s])
            within = dist <= config.max_distance_km
            demanders.append(d[within])
            suppliers.append(s[within])
            distances.append(dist[within])

    if not demanders:
        empty_i = np.zeros(0, dtype=np.int64)
        return empty_i, empty_i, np.zeros(0), np.zeros(0)

    dem = np.concatenate(demanders)
    sup = np.concatenate(suppliers)
    dist = np.concatenate(distances)
    return dem, sup, dist, acc[sup]


def select_top_sources(
    demander: np.ndarray,
    supplier: np.ndarray,
    distance_km: np.ndarray,
    supplier_acc: np.ndarray,
    max_sources: int,
) -> tuple[np.ndarray, np.ndarray]:
    """Keep at most ``max_sources`` links per demander.

    Ranking is by supplier accumulated area descending, then distance
    ascending, then supplier index ascending for reproducibility.
    """
    if demander.size == 0:
        return demander, supplier
    order = np.lexsort((supplier, distance_km, -supplier_acc, demander))
    dem_sorted = demander[order]
    sup_sorted = supplier[order]

    # rank within each demander group
    starts = np.ones(dem_sorted.size, dtype=bool)
    starts[1:] = dem_sorted[1:] != dem_sorted[:-1]
    group_start = np.maximum.accumulate(np.where(starts, np.arange(dem_sorted.size), 0))
    rank = np.arange(dem_sorted.size) - group_start

    keep = rank < max_sources
    return dem_sorted[keep], sup_sorted[keep]


def add_delta_outlet_links(
    graph: RoutingGraph,
    ford: np.ndarray,
    delta_mask: np.ndarray,
    demander: np.ndarray,
    supplier: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Append ``delta cell -> basin outlet`` links (design option R2).

    The outlet is the terminal cell of each delta cell's own routing basin, so
    ``ford(outlet) > ford(delta)`` holds and the DAG property is preserved.
    Links whose outlet coincides with the delta cell are skipped.
    """
    outlet = basin_terminal(graph)
    delta_cells = np.nonzero(delta_mask.ravel() & graph.active)[0]
    if delta_cells.size == 0:
        return demander, supplier

    tgt = outlet[delta_cells]
    keep = (tgt >= 0) & (tgt != delta_cells) & (ford[tgt] > ford[delta_cells])
    extra_d, extra_s = delta_cells[keep], tgt[keep]

    dem = np.concatenate([demander, extra_d])
    sup = np.concatenate([supplier, extra_s])
    pairs = np.unique(np.stack([dem, sup]), axis=1)
    return pairs[0], pairs[1]


def basin_terminal(graph: RoutingGraph) -> np.ndarray:
    """Return the terminal (outlet) flat index of each cell's routing basin."""
    n = graph.cell_id.size
    terminal = np.where(graph.downstream == NO_DOWNSTREAM, np.arange(n), graph.downstream)
    terminal[~graph.active] = -1
    # pointer doubling; the routing graph is a forest so this converges quickly
    for _ in range(64):
        nxt = np.where(terminal >= 0, terminal[np.maximum(terminal, 0)], -1)
        if np.array_equal(nxt, terminal):
            break
        terminal = nxt
    return terminal


def assemble_fields(
    graph: RoutingGraph,
    demander: np.ndarray,
    supplier: np.ndarray,
    max_sources: int,
) -> dict[str, np.ndarray]:
    """Build the ``receiving`` / ``Nreceiving`` / ``receiving_id`` arrays.

    ``receiving`` is stored at the *demander* cell and holds *supplier* ids;
    ``Nreceiving`` counts, at each supplier, how many demanders it serves.
    """
    ny, nx = graph.shape
    n = graph.cell_id.size

    order = np.lexsort((supplier, demander))
    dem, sup = demander[order], supplier[order]

    starts = np.ones(dem.size, dtype=bool)
    if dem.size:
        starts[1:] = dem[1:] != dem[:-1]
    group_start = np.maximum.accumulate(np.where(starts, np.arange(dem.size), 0)) if dem.size else np.zeros(0, int)
    slot = np.arange(dem.size) - group_start

    n_levels = int(slot.max()) + 1 if dem.size else 1
    if n_levels > max_sources:
        raise ValueError(f"per-cell source count {n_levels} exceeds max_sources={max_sources}")

    receiving = np.zeros((n_levels, n), dtype=np.int32)
    receiving[slot, dem] = graph.cell_id[sup].astype(np.int32)

    nreceiving = np.zeros(n, dtype=np.int32)
    np.add.at(nreceiving, sup, 1)

    fill = np.int32(-1)
    inactive = ~graph.active
    receiving[:, inactive] = fill
    nreceiving[inactive] = fill
    receiving_id = np.where(graph.active, graph.cell_id, -1).astype(np.int32)

    return {
        "receiving": receiving.reshape(n_levels, ny, nx),
        "Nreceiving": nreceiving.reshape(ny, nx),
        "receiving_id": receiving_id.reshape(ny, nx),
    }
