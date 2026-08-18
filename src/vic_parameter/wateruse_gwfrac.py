"""Sectoral groundwater fractions from the WaterGAP 0.5-degree Arc_ID tables.

The source is a pair of plain tables: ``Arc_ID -> VALUE`` per sector and an
``Arc_ID -> (lon, lat)`` lookup for the WaterGAP land grid (67,420 cells,
latitudes -55.75 to 83.75).  The fraction is a property of the 0.5-degree cell,
so downscaling to 5 arcmin is a straight replication -- no weighting applies.

Two things the legacy chain did loosely are tightened here:

* the Arc_ID join was a 67,420-iteration R loop; it is a vectorised lookup;
* missing cells were filled with ``cdo fillmiss``, an unconstrained
  interpolation.  Here the gap filling is an explicit nearest-valid-neighbour
  expansion with a bounded number of steps, and the number of cells it touched
  is reported rather than absorbed silently.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

HALF_DEGREE = 0.5
FACTOR = 6  # 0.5 degree -> 5 arcmin


def arc_id_to_grid(
    values: pd.DataFrame, lookup: pd.DataFrame, lat: np.ndarray, lon: np.ndarray
) -> np.ndarray:
    """Place ``Arc_ID`` values onto a regular 0.5-degree grid.

    ``values`` needs columns ``Arc_ID`` and ``VALUE``; ``lookup`` needs
    ``Arc_ID``, ``lon`` and ``lat``.  Cells with no Arc_ID come back as NaN.
    """
    merged = values.merge(lookup[["Arc_ID", "lon", "lat"]], on="Arc_ID", how="inner")
    grid = np.full((lat.size, lon.size), np.nan)

    lat_index = {round(float(v), 4): i for i, v in enumerate(lat)}
    lon_index = {round(float(v), 4): i for i, v in enumerate(lon)}
    rows = merged["lat"].round(4).map(lat_index)
    cols = merged["lon"].round(4).map(lon_index)
    ok = rows.notna() & cols.notna()
    grid[rows[ok].astype(int), cols[ok].astype(int)] = merged.loc[ok, "VALUE"].to_numpy()
    return grid


def fill_nearest(field: np.ndarray, target: np.ndarray, max_steps: int = 12) -> tuple[np.ndarray, dict]:
    """Expand valid values into ``target`` cells by repeated 4-neighbour dilation.

    Longitude wraps; latitude does not.  Returns the filled field and a report
    giving how many target cells were filled and at which step, so an unusually
    long reach shows up instead of being hidden.
    """
    out = field.copy()
    filled_at = np.zeros(field.shape, dtype=np.int16)
    need = target & ~np.isfinite(out)
    report = {"target_cells": int(target.sum()), "initially_missing": int(need.sum())}

    for step in range(1, max_steps + 1):
        if not need.any():
            break
        valid = np.isfinite(out)
        total = np.zeros_like(out)
        count = np.zeros(out.shape, dtype=np.int32)
        for shift, axis in ((1, 0), (-1, 0), (1, 1), (-1, 1)):
            v = np.roll(valid, shift, axis=axis)
            f = np.roll(np.where(valid, out, 0.0), shift, axis=axis)
            if axis == 0:  # latitude does not wrap
                if shift == 1:
                    v[0, :] = False
                else:
                    v[-1, :] = False
            total += np.where(v, f, 0.0)
            count += v
        newly = need & (count > 0)
        out[newly] = total[newly] / count[newly]
        filled_at[newly] = step
        need = need & ~newly

    report["filled"] = int((filled_at > 0).sum())
    report["still_missing"] = int(need.sum())
    report["max_fill_step"] = int(filled_at.max())
    report["filled_by_step"] = {int(s): int((filled_at == s).sum())
                                for s in np.unique(filled_at[filled_at > 0])}
    return out, report


def replicate_to_children(parent: np.ndarray, factor: int = FACTOR) -> np.ndarray:
    """Repeat each parent value over its nested children (a fraction does not split)."""
    return np.repeat(np.repeat(parent, factor, axis=0), factor, axis=1)
