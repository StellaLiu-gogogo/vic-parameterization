"""Calendar-exact temporal support for monthly MODIS aggregation."""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np
import xarray as xr


NOMINAL_COMPOSITE_DAYS = {
    "MCD15A2H": 8,
    "MCD43A3": 1,
    "MOD13A1": 16,
}


@dataclass(frozen=True)
class MonthlyContribution:
    year: int
    doy: int
    month: int
    overlap_days: int
    composite_days: int

    @property
    def fraction(self) -> float:
        return self.overlap_days / self.composite_days


def acquisition_dates(product: str, year: int) -> list[date]:
    """Return nominal MODIS acquisition starts, clipped to one calendar year."""
    if product not in NOMINAL_COMPOSITE_DAYS:
        raise ValueError(f"Unsupported MODIS product: {product}")
    step = NOMINAL_COMPOSITE_DAYS[product]
    first = date(year, 1, 1)
    days = 366 if calendar.isleap(year) else 365
    return [first + timedelta(days=offset) for offset in range(0, days, step)]


def monthly_contributions(product: str, year: int, month: int) -> list[MonthlyContribution]:
    """Return composite/month overlaps using actual calendar-day counts."""
    if not 1 <= month <= 12:
        raise ValueError("month must be 1..12")
    nominal = NOMINAL_COMPOSITE_DAYS.get(product)
    if nominal is None:
        raise ValueError(f"Unsupported MODIS product: {product}")
    month_start = date(year, month, 1)
    month_stop = (
        date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)
    )
    year_stop = date(year + 1, 1, 1)
    result = []
    for start in acquisition_dates(product, year):
        stop = min(start + timedelta(days=nominal), year_stop)
        overlap = max(0, (min(stop, month_stop) - max(start, month_start)).days)
        if overlap:
            result.append(
                MonthlyContribution(
                    year=year,
                    doy=(start - date(year, 1, 1)).days + 1,
                    month=month,
                    overlap_days=overlap,
                    composite_days=(stop - start).days,
                )
            )
    if sum(item.overlap_days for item in result) != calendar.monthrange(year, month)[1]:
        raise AssertionError("Composite overlaps do not close to the calendar month")
    return result


def weighted_monthly_mean(
    observations: list[xr.DataArray],
    supports: list[xr.DataArray],
    overlap_days: list[int],
    *,
    name: str,
) -> xr.Dataset:
    """Combine class-conditioned observations with spatial and temporal support."""
    if not observations or not (
        len(observations) == len(supports) == len(overlap_days)
    ):
        raise ValueError("observations, supports and overlap_days must have equal non-zero length")
    if any(days <= 0 for days in overlap_days):
        raise ValueError("overlap days must be positive")
    aligned = xr.align(*observations, *supports, join="exact")
    n = len(observations)
    values = aligned[:n]
    counts = aligned[n:]
    numerator = xr.zeros_like(values[0], dtype="float64")
    denominator = xr.zeros_like(counts[0], dtype="float64")
    temporal_days = xr.zeros_like(counts[0], dtype="float32")
    for value, support, days in zip(values, counts, overlap_days):
        valid = np.isfinite(value) & (support > 0)
        weight = support.where(valid, 0).astype("float64") * days
        numerator = numerator + value.fillna(0).astype("float64") * weight
        denominator = denominator + weight
        temporal_days = temporal_days + valid.astype("float32") * days
    mean = xr.full_like(values[0], np.nan, dtype="float32")
    mean = xr.where(denominator > 0, numerator / denominator, mean).astype("float32")
    mean.name = name
    mean.attrs.update(values[0].attrs)
    mean.attrs["temporal_aggregation"] = "overlap_days * valid_subcell_count"
    return xr.Dataset(
        {
            name: mean,
            "weighted_subcell_days": denominator.astype("float32"),
            "valid_temporal_days": temporal_days,
        }
    )
