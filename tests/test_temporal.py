from datetime import date

import numpy as np
import xarray as xr

from vic_parameter.modis.temporal import (
    acquisition_dates,
    monthly_contributions,
    weighted_monthly_mean,
)
from vic_parameter.modis.production_plan import build_tile_month_plan


def test_composite_month_closure_and_leap_year():
    assert len(acquisition_dates("MCD15A2H", 2003)) == 46
    assert len(acquisition_dates("MCD43A3", 2004)) == 366
    assert sum(x.overlap_days for x in monthly_contributions("MOD13A1", 2004, 2)) == 29


def test_july_mcd15_overlap_matches_confirmed_gate():
    got = {x.doy: x.overlap_days for x in monthly_contributions("MCD15A2H", 2003, 7)}
    assert got == {177: 3, 185: 8, 193: 8, 201: 8, 209: 4}


def test_weighted_monthly_mean_uses_days_and_subcells():
    coords = {"veg_class": [1], "lat": [0.0], "lon": [0.0]}
    a = xr.DataArray([[[2.0]]], coords=coords, dims=coords)
    b = xr.DataArray([[[8.0]]], coords=coords, dims=coords)
    sa = xr.ones_like(a) * 2
    sb = xr.ones_like(b)
    result = weighted_monthly_mean([a, b], [sa, sb], [3, 2], name="lai")
    assert np.isclose(result.lai.item(), (2 * 2 * 3 + 8 * 1 * 2) / 8)
    assert result.valid_temporal_days.item() == 5
    assert result.weighted_subcell_days.item() == 8


def test_production_plan_deduplicates_month_acquisitions():
    plan = build_tile_month_plan(
        product="MCD43A3", years=range(2003, 2004), tiles=["h10v08", "h18v03"]
    )
    assert plan["month_count"] == 12
    assert plan["batch_count"] == 24
    assert "acquisitions" not in plan["batches"][0]
    assert len(plan["months"][0]["acquisitions"]) == 31
