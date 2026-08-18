"""Conservative 0.5-degree to 5-arcmin downscaling for gridded water demand.

The ISIMIP sectoral demands are already gridded at 0.5 degrees, so the natural
operation is parent-to-child: each 0.5-degree cell hands its total to the 36
5-arcmin cells nested inside it, split by a spatial proxy.

The legacy chain achieved this with ``remapcon`` (which replicates the parent
value into every child) followed by a multiplication with weights that sum to
one.  That is conservative in principle, but the weights are NaN wherever the
parent holds no population at all, and the subsequent ``setmisstoc,0`` then
discarded the parent's entire demand.  Roughly 2.7% of global domestic demand
disappeared this way.

Here a parent whose proxy is empty falls back to spreading its total evenly
over its active children, so no demand is lost; a parent with no active child
at all is reported separately rather than silently dropped.
"""

from __future__ import annotations

import numpy as np

FACTOR = 6  # 0.5 degree / 5 arcmin


def _as_blocks(field: np.ndarray, factor: int) -> np.ndarray:
    """Reshape a child grid into ``(n_parents, factor**2)`` blocks."""
    ny, nx = field.shape
    if ny % factor or nx % factor:
        raise ValueError(f"child grid {field.shape} not divisible by {factor}")
    blocks = field.reshape(ny // factor, factor, nx // factor, factor)
    return blocks.transpose(0, 2, 1, 3).reshape((ny // factor) * (nx // factor), factor * factor)


def distribute_parent_to_children(
    parent: np.ndarray,
    proxy: np.ndarray,
    active: np.ndarray | None = None,
    factor: int = FACTOR,
) -> tuple[np.ndarray, dict[str, float]]:
    """Split each parent cell's total over its children in proportion to ``proxy``.

    ``parent`` is the coarse field (one value per parent cell), ``proxy`` and
    ``active`` are on the child grid.  Returns the child field and a report.

    Weight rules, in order:

    1. proxy inside the parent, restricted to active children;
    2. if that is empty, an even split over the parent's active children;
    3. if the parent has no active child, its total is reported as lost.
    """
    child_shape = proxy.shape
    if parent.shape != (child_shape[0] // factor, child_shape[1] // factor):
        raise ValueError(f"parent {parent.shape} does not match child {child_shape} at factor {factor}")

    weights = _as_blocks(np.where(np.isfinite(proxy), proxy, 0.0), factor).astype(np.float64)
    weights = np.maximum(weights, 0.0)
    if active is None:
        usable = np.ones_like(weights, dtype=bool)
    else:
        usable = _as_blocks(active, factor).astype(bool)
    weights = np.where(usable, weights, 0.0)

    totals = np.where(np.isfinite(parent), parent, 0.0).ravel().astype(np.float64)

    denom = weights.sum(axis=1)
    fallback = (denom <= 0.0) & (totals != 0.0)
    even = usable.astype(np.float64)
    even_denom = even.sum(axis=1)

    use_even = fallback & (even_denom > 0)
    weights[use_even] = even[use_even]
    denom = np.where(use_even, even_denom, denom)

    lost = fallback & (even_denom <= 0)
    share = np.zeros_like(weights)
    ok = denom > 0
    share[ok] = weights[ok] / denom[ok][:, None]

    child_blocks = share * totals[:, None]
    ny, nx = child_shape
    child = child_blocks.reshape(ny // factor, nx // factor, factor, factor)
    child = child.transpose(0, 2, 1, 3).reshape(ny, nx)

    report = {
        "parent_total": float(totals.sum()),
        "child_total": float(child.sum()),
        "parents_with_demand": int((totals != 0).sum()),
        "parents_using_proxy": int((~fallback & (totals != 0) & ok).sum()),
        "parents_using_even_fallback": int(use_even.sum()),
        "parents_without_active_child": int(lost.sum()),
        "total_lost": float(totals[lost].sum()),
    }
    report["relative_error"] = (
        (report["child_total"] - report["parent_total"]) / report["parent_total"]
        if report["parent_total"] else 0.0
    )
    return child, report


def aggregate_children_to_parent(child: np.ndarray, factor: int = FACTOR) -> np.ndarray:
    """Sum a child grid back onto its parent grid (for conservation checks)."""
    ny, nx = child.shape
    return child.reshape(ny // factor, factor, nx // factor, factor).sum(axis=(1, 3))
