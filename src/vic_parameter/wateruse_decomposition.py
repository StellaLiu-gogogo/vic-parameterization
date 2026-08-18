"""Water-use aware FILE decomposition for VIC.

``wu_init.c`` resolves every receiving link inside ``local_domain``, so a link
whose two ends land on different MPI ranks is silently dropped.  VIC assigns
whole decomposition groups to ranks and never splits one
(``rout_decomposition.c:345-357``), therefore every link must stay inside a
single group.

Merging every routing basin that a cross-basin link touches would percolate:
neighbouring basins meet all along their divide, so the merged components
collapse into one giant block and the usable rank count with it.  The merge is
therefore capped -- links that would push a component past ``cap`` are dropped
instead.  Because a single routing basin can never be split, the natural cap is
the size of the largest basin, which keeps the product exactly as parallelisable
as the routing-only decomposition it derives from.
"""

from __future__ import annotations

import numpy as np


class CappedUnionFind:
    """Union-find that refuses any merge exceeding a component size cap."""

    def __init__(self, sizes: np.ndarray, cap: int) -> None:
        self.parent = np.arange(sizes.size, dtype=np.int64)
        self.size = sizes.astype(np.int64).copy()
        self.cap = int(cap)

    def find(self, a: int) -> int:
        root = a
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[a] != root:  # path compression
            self.parent[a], a = root, self.parent[a]
        return root

    def union(self, a: int, b: int) -> bool:
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return True
        if self.size[ra] + self.size[rb] > self.cap:
            return False
        if self.size[ra] < self.size[rb]:
            ra, rb = rb, ra
        self.parent[rb] = ra
        self.size[ra] += self.size[rb]
        return True


def merge_basins_with_cap(
    basin_of_link_end: tuple[np.ndarray, np.ndarray],
    basin_sizes: np.ndarray,
    priority: np.ndarray,
    cap: int,
) -> tuple[np.ndarray, np.ndarray]:
    """Merge basins joined by cross-basin links, subject to a size cap.

    ``priority`` is processed in descending order so the most valuable links
    (largest supplying river) claim the available merge budget first.

    Returns ``(component_label_per_basin, accepted_link_mask)``.
    """
    basin_a, basin_b = basin_of_link_end
    uf = CappedUnionFind(basin_sizes, cap)

    cross = basin_a != basin_b
    accepted = np.ones(basin_a.size, dtype=bool)
    order = np.argsort(-priority, kind="stable")
    for idx in order:
        if not cross[idx]:
            continue  # within-basin links are free
        accepted[idx] = uf.union(int(basin_a[idx]), int(basin_b[idx]))

    roots = np.array([uf.find(i) for i in range(basin_sizes.size)], dtype=np.int64)
    _, labels = np.unique(roots, return_inverse=True)
    return labels, accepted


def pack_components(component_sizes: np.ndarray, n_groups: int) -> np.ndarray:
    """Greedy largest-first bin packing of components into ``n_groups`` groups.

    Mirrors the strategy VIC itself uses to place groups on ranks, so the
    resulting group sizes are a faithful preview of the per-rank load.
    """
    if n_groups < 1:
        raise ValueError("n_groups must be >= 1")
    n_groups = min(n_groups, component_sizes.size)
    group_of_component = np.empty(component_sizes.size, dtype=np.int64)
    load = np.zeros(n_groups, dtype=np.int64)
    for comp in np.argsort(-component_sizes, kind="stable"):
        target = int(np.argmin(load))
        group_of_component[comp] = target
        load[target] += int(component_sizes[comp])
    return group_of_component


def build_decomposition(
    basin_map: np.ndarray,
    active: np.ndarray,
    demander: np.ndarray,
    supplier: np.ndarray,
    priority: np.ndarray,
    n_groups: int,
    cap: int | None = None,
) -> dict[str, object]:
    """Build a water-use aware group field and report what it cost.

    ``basin_map`` is the flat routing-basin id per cell (negative where
    inactive).  Returns the group field, the accepted-link mask and a summary.
    """
    basin_flat = basin_map.ravel()
    active_flat = active.ravel()
    idx_active = np.nonzero(active_flat)[0]

    unique_basins, inverse = np.unique(basin_flat[idx_active], return_inverse=True)
    basin_sizes = np.bincount(inverse, minlength=unique_basins.size).astype(np.int64)

    position = np.full(basin_flat.size, -1, dtype=np.int64)
    position[idx_active] = inverse

    if cap is None:
        cap = int(basin_sizes.max())

    labels, accepted = merge_basins_with_cap(
        (position[demander], position[supplier]), basin_sizes, priority, cap
    )

    component_sizes = np.bincount(labels, weights=basin_sizes).astype(np.int64)
    group_of_component = pack_components(component_sizes, n_groups)
    group_of_basin = group_of_component[labels]

    group_field = np.full(basin_flat.size, -1, dtype=np.int32)
    group_field[idx_active] = group_of_basin[position[idx_active]].astype(np.int32)

    group_sizes = np.bincount(group_field[idx_active], minlength=n_groups)
    n_cross = int((position[demander] != position[supplier]).sum())
    n_active = idx_active.size

    summary = {
        "routing_basins": int(unique_basins.size),
        "largest_routing_basin": int(basin_sizes.max()),
        "merge_cap": int(cap),
        "cross_basin_links": n_cross,
        "cross_basin_links_dropped": int((~accepted).sum()),
        "cross_basin_links_dropped_pct": round(100.0 * float((~accepted).sum()) / max(n_cross, 1), 3),
        "links_total": int(demander.size),
        "links_kept": int(accepted.sum()),
        "merged_components": int(component_sizes.size),
        "largest_component": int(component_sizes.max()),
        "n_groups": int(n_groups),
        "largest_group": int(group_sizes.max()),
        "smallest_group": int(group_sizes.min()),
        "empty_groups": int((group_sizes == 0).sum()),
        "max_usable_ntasks": round(float(n_active) / float(group_sizes.max()), 2),
    }
    return {"group_field": group_field.reshape(basin_map.shape), "accepted": accepted, "summary": summary}
