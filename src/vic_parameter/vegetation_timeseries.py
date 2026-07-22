"""Assemble validated monthly vegetation fields into VIC-ready time structures."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import xarray as xr


def _month_start(year: int, month: int) -> np.datetime64:
    if not 1 <= month <= 12:
        raise ValueError("month must be 1..12")
    return np.datetime64(f"{year:04d}-{month:02d}-01")


def assemble_dynamic_monthly(
    monthly: Sequence[xr.Dataset],
    *,
    variable: str,
    support_variable: str = "weighted_subcell_days",
) -> xr.Dataset:
    """Concatenate one-field monthly datasets on a strict continuous time axis."""
    if not monthly:
        raise ValueError("No monthly datasets supplied")
    pieces = []
    for dataset in monthly:
        if variable not in dataset or support_variable not in dataset:
            raise KeyError(f"Monthly dataset lacks {variable} or {support_variable}")
        try:
            year = int(dataset.attrs["year"])
            month = int(dataset.attrs["month"])
        except KeyError as error:
            raise ValueError("Each monthly dataset requires year and month attrs") from error
        pieces.append(
            dataset[[variable, support_variable]].expand_dims(
                time=[_month_start(year, month)]
            )
        )
    dynamic = xr.concat(pieces, dim="time", join="exact").sortby("time")
    times = dynamic.time.values.astype("datetime64[M]")
    if len(np.unique(times)) != len(times):
        raise ValueError("Duplicate year-month in dynamic vegetation series")
    expected = np.arange(times[0], times[-1] + np.timedelta64(1, "M"), dtype="datetime64[M]")
    if not np.array_equal(times, expected):
        raise ValueError("Dynamic vegetation series has missing months")
    dynamic.attrs.update(
        temporal_form="dynamic monthly vegetation history",
        support_definition="valid native subcells multiplied by calendar overlap days",
    )
    return dynamic


def static_monthly_climatology(
    dynamic: xr.Dataset,
    *,
    variable: str,
    support_variable: str = "weighted_subcell_days",
) -> xr.Dataset:
    """Create a 12-month support-weighted climatology from a dynamic series."""
    if variable not in dynamic or support_variable not in dynamic:
        raise KeyError(f"Dynamic dataset lacks {variable} or {support_variable}")
    support = dynamic[support_variable].where(np.isfinite(dynamic[variable]), 0)
    numerator = (dynamic[variable].fillna(0) * support).groupby("time.month").sum("time")
    denominator = support.groupby("time.month").sum("time")
    climatology = xr.where(denominator > 0, numerator / denominator, np.nan).astype("float32")
    climatology.name = variable
    result = xr.Dataset(
        {
            variable: climatology,
            support_variable: denominator.astype("float32"),
        }
    )
    if not np.array_equal(result.month.values, np.arange(1, 13)):
        raise ValueError("Static climatology does not contain all 12 calendar months")
    result.attrs.update(
        temporal_form="static 12-month vegetation climatology",
        climatology_weighting="weighted_subcell_days across source years",
        source_start=str(dynamic.time.values[0])[:10],
        source_end=str(dynamic.time.values[-1])[:10],
    )
    return result
