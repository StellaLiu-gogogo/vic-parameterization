"""Turn the corrected GDW reservoir database into a tiered per-cell dam table.

The upstream database is ``GDW_reservoirs_corrected_5min.csv``, produced by the
legacy ``01CreateDamDatabase.py``: every GDW v1.0 reservoir snapped onto the 5
arcmin grid, carrying

``MODEL_LONG_DD`` / ``MODEL_LAT_DD``
    the grid cell the reservoir was snapped to;
``MODEL_AREA_FRAC``
    reported catchment area over cell area, capped at 1.  It separates *local*
    reservoirs, which intercept part of the runoff generated inside their own
    cell, from *global* ones, which sit on the routed river and intercept
    discharge;
``MODEL_CATCH_FRAC``
    the symmetric ratio between the reported catchment area and the modelled
    flow accumulation at the snapped cell (>= 1, lower is better).  A snapping
    diagnostic only -- see :data:`TIERS_V1` for why it is not a filter.

Selection is deliberately split into a small number of named tiers rather than
free-form thresholds, so a parameter file can always be traced back to one
reproducible rule set.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

#: Columns coerced to numeric before any threshold is applied.
NUMERIC_COLUMNS = (
    "CAP_MCM",
    "AREA_SKM",
    "CATCH_SKM",
    "DAM_HGT_M",
    "POWER_MW",
    "DOR_PC",
    "MODEL_AREA_FRAC",
    "MODEL_CATCH_FRAC",
    "MODEL_LONG_DD",
    "MODEL_LAT_DD",
)

#: Year columns consulted, in order of preference, by :func:`resolve_build_year`.
YEAR_COLUMNS = ("YEAR", "YEAR_DAM", "ALT_YEAR", "PRE_YEAR", "YEAR_BUILT")

#: Plausible construction years.  GDW uses -99 and 0 for "unknown".
YEAR_RANGE = (1000, 2100)


@dataclass(frozen=True)
class DamTier:
    """One reproducible level of detail.

    ``quality_max``
        GDW ``QUALITY`` prefix, 1 = best.  4 admits records whose attributes
        were inferred rather than reported.
    ``dor_min``
        Degree of regulation in percent: reservoir capacity over mean annual
        river flow.  It is the criterion that asks whether the reservoir
        actually regulates the river it sits on, and is held at 10 across all
        tiers because relaxing it adds reservoirs that cannot influence routing.
    ``cap_min``
        Storage capacity in hm3.  This is the knob that separates the tiers.
    """

    name: str
    quality_max: int
    dor_min: float
    cap_min: float
    label: str


#: Tier set v1.  ``T1_core`` reproduces the legacy ``q3cap500`` selection and
#: ``T3_extended`` the legacy ``q4cap20`` one, so older parameter files remain
#: comparable.
#:
#: No tier filters on ``MODEL_CATCH_FRAC``.  It correlates with reservoir size --
#: a large catchment rarely matches a 5 arcmin accumulation grid within the 3x3
#: search window the snapping used -- so a cap on it removes the largest
#: reservoirs first.  At ``T1_core`` a cap of 5 drops storage coverage from
#: 78.6% to 52.8% of instream GDW storage.  The fix belongs in the snapping, not
#: in the selection; :func:`select_records` still exposes ``match_max`` for
#: sensitivity work.
TIERS_V1: dict[str, DamTier] = {
    tier.name: tier
    for tier in (
        DamTier("T1_core", 3, 10.0, 500.0, "core / high-impact reservoirs only"),
        DamTier("T2_standard", 3, 10.0, 100.0, "standard: large + medium reservoirs"),
        DamTier(
            "T3_extended",
            4,
            10.0,
            20.0,
            "extended: adds small regulating reservoirs (legacy q4cap20)",
        ),
        DamTier("T4_dense", 4, 10.0, 5.0, "dense: near-complete instream GDW coverage"),
    )
}


def quality_number(value: object) -> float:
    """First digit of a GDW ``QUALITY`` string, e.g. ``"3: Fair"`` -> ``3``."""
    for char in str(value)[:3]:
        if char.isdigit():
            return float(char)
    return np.nan


def resolve_build_year(frame: pd.DataFrame) -> pd.Series:
    """Earliest plausible construction year per record.

    GDW spreads the year over several columns and marks unknowns as -99 or 0.
    Values outside :data:`YEAR_RANGE` are treated as unknown so they cannot
    reach the parameter file, where a nonsensical year silently disables a dam.
    """
    out = pd.Series(np.nan, index=frame.index, dtype=float)
    low, high = YEAR_RANGE
    for column in YEAR_COLUMNS:
        if column not in frame.columns:
            continue
        year = pd.to_numeric(frame[column], errors="coerce")
        out = out.fillna(year.where((year >= low) & (year <= high)))
    return out


def coerce_numeric(frame: pd.DataFrame) -> pd.DataFrame:
    """Normalise GDW's -99 sentinel and cast the threshold columns to numbers."""
    out = frame.replace(-99, np.nan)
    for column in NUMERIC_COLUMNS:
        if column in out.columns:
            out[column] = pd.to_numeric(out[column], errors="coerce")
    out["QNUM"] = out["QUALITY"].map(quality_number) if "QUALITY" in out else np.nan
    out["YEAR"] = resolve_build_year(out)
    return out


def select_records(
    frame: pd.DataFrame,
    tier: DamTier,
    *,
    in_mask: pd.Series | np.ndarray | None = None,
    match_max: float | None = None,
) -> pd.DataFrame:
    """Apply one tier's thresholds.

    ``in_mask`` marks records whose snapped cell is active in the VIC domain.
    A dam outside the mask is invisible to the plugin -- its ``id`` can never
    match ``id_map`` -- so it is dropped here instead of occupying a
    ``dam_class`` slot that does nothing.
    """
    keep = (
        frame["INSTREAM"].eq("Instream")
        & frame["QNUM"].le(tier.quality_max)
        & frame["CAP_MCM"].ge(tier.cap_min)
        & frame["DOR_PC"].fillna(-1).ge(tier.dor_min)
    )
    if in_mask is not None:
        keep &= np.asarray(in_mask, dtype=bool)
    if match_max is not None:
        keep &= frame["MODEL_CATCH_FRAC"].le(match_max)
    return frame[keep].copy()


def merge_records_per_cell(frame: pd.DataFrame) -> pd.DataFrame:
    """Aggregate records that snapped to the same 5 arcmin cell.

    VIC indexes dams by grid cell, so co-located reservoirs must become one
    entry.  The aggregation follows the legacy ``saveCombination.R``:

    ==================  =========  ====================================
    column              rule       reason
    ==================  =========  ====================================
    ``CAP_MCM``         sum        total storage available in the cell
    ``MODEL_AREA_FRAC`` sum, <= 1  combined share of the cell intercepted
    ``YEAR``            min        regulated from the first dam onwards
    ``CATCH_SKM``       max        the cell drains the largest catchment
    ``DOR_PC``          max        strongest regulation in the cell
    ``MODEL_CATCH_FRAC``min        best snapping match in the cell
    ``USE_IRRI/SUPP``   presence   0/1 flags, as the plugin expects
    ==================  =========  ====================================

    ``NDAM_MERGED`` records how many GDW records went into the cell.
    """
    keys = ["MODEL_LONG_DD", "MODEL_LAT_DD"]
    grouped = frame.groupby(keys, dropna=False)
    out = pd.DataFrame(
        {
            "CAP_MCM": grouped["CAP_MCM"].sum(min_count=1),
            "MODEL_AREA_FRAC": grouped["MODEL_AREA_FRAC"].sum(min_count=1).clip(upper=1.0),
            "YEAR": grouped["YEAR"].min(),
            "CATCH_SKM": grouped["CATCH_SKM"].max(),
            "DOR_PC": grouped["DOR_PC"].max(),
            "MODEL_CATCH_FRAC": grouped["MODEL_CATCH_FRAC"].min(),
            "NDAM_MERGED": grouped.size(),
        }
    )
    for column in ("USE_IRRI", "USE_SUPP"):
        if column in frame.columns:
            out[column] = grouped[column].apply(
                lambda values: int((values.fillna("").astype(str).str.strip() != "").any())
            )
        else:
            out[column] = 0
    return out.reset_index()


def split_local_global(frame: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split on ``MODEL_AREA_FRAC``: local (< 1) versus global (>= 1).

    The two are merged separately, as in the legacy chain, because the plugin
    drives them with different inflow terms and supports several dams per cell
    (``dam_con_map[i].nd_active``).  A cell holding both therefore yields two
    ``dam_class`` entries sharing one ``id``, which is legal.
    """
    return frame[frame["MODEL_AREA_FRAC"] < 1].copy(), frame[frame["MODEL_AREA_FRAC"] >= 1].copy()
