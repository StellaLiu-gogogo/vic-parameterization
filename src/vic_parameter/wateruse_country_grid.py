"""Fractional country coverage on the official 5 arc-minute grid.

The legacy chain rasterised country polygons directly onto the 5-arcmin grid,
which assigns every cell to exactly one country.  Coastal and border cells then
carry their whole area into a single country, and any national total spread
over them is misattributed.

Here each 5-arcmin cell is subdivided into ``subsample**2`` sub-cells, the
polygons are burned at that finer resolution, and the per-country area share of
each 5-arcmin cell is counted.  The result is a sparse table of
``(country, cell, fraction)`` where the fractions of a cell sum to at most one
(less than one where the cell is partly ocean).

Countries are identified by their UN M49 code, which is what the FAOSTAT area
table carries as ``M49 Code``, so national statistics join without a name
lookup.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class CountryFractions:
    """Sparse per-cell country shares on a regular grid."""

    country: np.ndarray  # (n,) int64 UN M49 code
    cell: np.ndarray  # (n,) int64 flat index into the 5-arcmin grid
    fraction: np.ndarray  # (n,) float64 area share of the cell
    shape: tuple[int, int]

    def total_fraction_per_cell(self) -> np.ndarray:
        out = np.zeros(self.shape[0] * self.shape[1], dtype=np.float64)
        np.add.at(out, self.cell, self.fraction)
        return out.reshape(self.shape)

    def countries(self) -> np.ndarray:
        return np.unique(self.country)


def fractions_from_subgrid(
    subgrid: np.ndarray, subsample: int, nodata: int = 0
) -> CountryFractions:
    """Collapse a burned sub-grid into per-cell country fractions.

    ``subgrid`` has shape ``(ny * subsample, nx * subsample)`` and holds the UN
    code of each sub-cell, or ``nodata`` outside every polygon.
    """
    sy, sx = subgrid.shape
    if sy % subsample or sx % subsample:
        raise ValueError(f"sub-grid {subgrid.shape} not divisible by {subsample}")
    ny, nx = sy // subsample, sx // subsample

    blocks = subgrid.reshape(ny, subsample, nx, subsample)
    blocks = blocks.transpose(0, 2, 1, 3).reshape(ny * nx, subsample * subsample)

    cell_idx = np.repeat(np.arange(ny * nx, dtype=np.int64), subsample * subsample)
    codes = blocks.ravel().astype(np.int64)
    keep = codes != nodata
    if not keep.any():
        empty = np.zeros(0, dtype=np.int64)
        return CountryFractions(empty, empty, np.zeros(0), (ny, nx))

    pairs = np.stack([codes[keep], cell_idx[keep]])
    uniq, counts = np.unique(pairs, axis=1, return_counts=True)
    return CountryFractions(
        country=uniq[0],
        cell=uniq[1],
        fraction=counts / float(subsample * subsample),
        shape=(ny, nx),
    )


def distribute_national_totals(
    national: dict[int, float],
    fractions: CountryFractions,
    proxy: np.ndarray,
    active: np.ndarray | None = None,
) -> np.ndarray:
    """Spread national totals over cells in proportion to a spatial proxy.

    ``weight(country, cell) = proxy(cell) * fraction(country, cell)``; each
    country's total is divided among its cells by that weight, so the sum over
    a country's cells reproduces its national total exactly.  A country whose
    weights are all zero (no proxy signal anywhere inside it) falls back to
    area shares, which keeps the total rather than silently dropping it.

    ``proxy`` and ``active`` are 2-D on the target grid.  Cells outside
    ``active`` get zero weight, so their share is redistributed inside the same
    country instead of being lost.
    """
    flat_proxy = np.where(np.isfinite(proxy), proxy, 0.0).ravel().astype(np.float64)
    flat_proxy = np.maximum(flat_proxy, 0.0)
    if active is not None:
        flat_proxy = np.where(active.ravel(), flat_proxy, 0.0)

    out = np.zeros(fractions.shape[0] * fractions.shape[1], dtype=np.float64)
    order = np.argsort(fractions.country, kind="stable")
    country = fractions.country[order]
    cell = fractions.cell[order]
    frac = fractions.fraction[order]

    boundaries = np.flatnonzero(np.r_[True, country[1:] != country[:-1], True])
    for start, stop in zip(boundaries[:-1], boundaries[1:]):
        code = int(country[start])
        total = national.get(code)
        if not total:
            continue
        cells = cell[start:stop]
        weights = frac[start:stop] * flat_proxy[cells]
        denom = weights.sum()
        if denom <= 0.0:
            weights = frac[start:stop].copy()
            if active is not None:
                weights = np.where(active.ravel()[cells], weights, 0.0)
            denom = weights.sum()
            if denom <= 0.0:
                continue  # country lies entirely outside the active domain
        np.add.at(out, cells, total * weights / denom)
    return out.reshape(fractions.shape)


def conservation_report(
    field: np.ndarray, national: dict[int, float], fractions: CountryFractions
) -> dict[str, float]:
    """Compare the gridded field summed per country against the national input."""
    flat = field.ravel()
    per_country: dict[int, float] = {}
    for code in fractions.countries():
        sel = fractions.country == code
        cells = np.unique(fractions.cell[sel])
        per_country[int(code)] = float(flat[cells].sum())

    requested = sum(v for k, v in national.items() if k in per_country)
    delivered = float(flat.sum())
    dropped = sum(v for k, v in national.items() if k not in per_country)
    return {
        "national_total_requested": requested + dropped,
        "national_total_with_grid_cells": requested,
        "gridded_total": delivered,
        "absolute_error": delivered - requested,
        "relative_error": (delivered - requested) / requested if requested else 0.0,
        "countries_without_grid_cells": len([k for k in national if k not in per_country]),
        "total_dropped_for_missing_countries": dropped,
    }


#: FAOSTAT reports dissolved states for the years they existed, while a 2008
#: boundary set only carries their successors.  Each key is the M49 code FAOSTAT
#: uses; the values are the successor codes present in the polygon set.  A
#: dissolved state's national total is then spread over the union of successor
#: territories, weighted by the same proxy, which conserves the total.
DISSOLVED_STATE_SUCCESSORS: dict[int, list[int]] = {
    810: [51, 31, 112, 233, 268, 398, 417, 428, 440, 498, 643, 762, 795, 804, 860],  # USSR
    890: [70, 191, 807, 705, 688, 499],  # Yugoslav SFR
    200: [203, 703],                      # Czechoslovakia
    58: [56, 442],                        # Belgium-Luxembourg
    230: [231, 232],                      # Ethiopia PDR -> Ethiopia + Eritrea
    891: [688, 499],                      # Serbia and Montenegro (1992-2006)
    #: The 2011 partition runs the other way: FAOSTAT has the successors, the
    #: polygons only the former state.
    729: [736],                           # Sudan (post-2011) -> Sudan (former)
    728: [736],                           # South Sudan      -> Sudan (former)
}


def expand_alias_groups(
    fractions: CountryFractions, groups: dict[int, list[int]] | None = None
) -> CountryFractions:
    """Add synthetic country entries covering the union of successor territories.

    The originals are kept, so both the dissolved state and its successors can
    be looked up; only one of them carries a national total in any given year.
    """
    groups = DISSOLVED_STATE_SUCCESSORS if groups is None else groups
    extra_country, extra_cell, extra_fraction = [], [], []
    for alias, successors in groups.items():
        sel = np.isin(fractions.country, successors)
        if not sel.any():
            continue
        extra_country.append(np.full(int(sel.sum()), alias, dtype=fractions.country.dtype))
        extra_cell.append(fractions.cell[sel])
        extra_fraction.append(fractions.fraction[sel])

    if not extra_country:
        return fractions
    return CountryFractions(
        country=np.concatenate([fractions.country] + extra_country),
        cell=np.concatenate([fractions.cell] + extra_cell),
        fraction=np.concatenate([fractions.fraction] + extra_fraction),
        shape=fractions.shape,
    )
