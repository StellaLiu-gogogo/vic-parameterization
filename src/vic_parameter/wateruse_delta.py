"""Aggregate the Tessler (2015) delta map to the official 5 arc-minute grid.

Reproduces the majority rule used by Droppers' ``CreateDeltaMap.R`` and Liu's
Python port: value 0 and the GeoTIFF nodata code are treated as no-data, a
block is no-data when *more than* half of its cells are no-data, and otherwise
takes the modal delta id among the valid cells.  Ties are resolved towards the
smallest id so the result is reproducible.

The 5-arcmin delta cells are the demanding cells of the ``R2`` design option:
each one is linked to the outlet of its own routing basin, restoring the
long-range transfer capability that the legacy network lost.
"""

from __future__ import annotations

import numpy as np

TESSLER_NODATA = 255


def aggregate_majority(
    data: np.ndarray,
    nodata_mask: np.ndarray,
    factor_y: int,
    factor_x: int,
    fill_value: int = -1,
) -> np.ndarray:
    """Block-aggregate integer codes by majority vote.

    ``data`` is reshaped into ``(ny // factor_y, factor_y, nx // factor_x,
    factor_x)`` blocks.  A block whose no-data share exceeds 50% yields
    ``fill_value``.
    """
    ny, nx = data.shape
    if ny % factor_y or nx % factor_x:
        raise ValueError(f"grid {data.shape} is not divisible by ({factor_y}, {factor_x})")

    blocks = data.reshape(ny // factor_y, factor_y, nx // factor_x, factor_x)
    masks = nodata_mask.reshape(ny // factor_y, factor_y, nx // factor_x, factor_x)
    blocks = blocks.transpose(0, 2, 1, 3).reshape(ny // factor_y, nx // factor_x, -1)
    masks = masks.transpose(0, 2, 1, 3).reshape(ny // factor_y, nx // factor_x, -1)

    per_block = blocks.shape[-1]
    n_nodata = masks.sum(axis=-1)
    out = np.full(blocks.shape[:2], fill_value, dtype=np.int32)

    resolvable = n_nodata * 2 <= per_block  # "more than half" is nodata -> fill
    if not resolvable.any():
        return out

    codes = np.where(masks, -1, blocks)
    rows, cols = np.nonzero(resolvable)
    for r, c in zip(rows, cols):
        values = codes[r, c]
        values = values[values >= 0]
        if values.size == 0:
            continue
        uniq, counts = np.unique(values, return_counts=True)
        out[r, c] = int(uniq[np.argmax(counts)])  # np.unique sorts -> ties take the smallest id
    return out


def tessler_to_5min(
    raw: np.ndarray,
    nodata: int = TESSLER_NODATA,
    factor: int = 2,
    fill_value: int = -1,
) -> np.ndarray:
    """Aggregate the raw Tessler array (north-up, global) to 5 arc-minute."""
    mask = (raw == nodata) | (raw == 0)
    return aggregate_majority(raw.astype(np.int32), mask, factor, factor, fill_value)


def clip_to_domain(
    field: np.ndarray,
    source_lat: np.ndarray,
    target_lat: np.ndarray,
    fill_value: int = -1,
) -> np.ndarray:
    """Select the rows of a global 5-arcmin field that match the model domain."""
    index = {round(float(v), 6): i for i, v in enumerate(source_lat)}
    try:
        rows = [index[round(float(v), 6)] for v in target_lat]
    except KeyError as exc:  # pragma: no cover - guards against a grid mismatch
        raise ValueError(f"target latitude {exc} absent from the source grid") from exc
    return field[rows, :]
