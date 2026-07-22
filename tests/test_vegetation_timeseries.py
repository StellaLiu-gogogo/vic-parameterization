import numpy as np
import xarray as xr

from vic_parameter.vegetation_timeseries import (
    assemble_dynamic_monthly,
    static_monthly_climatology,
)


def _monthly(year, month, value, support):
    coords = {"veg_class": [1], "lat": [0.0], "lon": [0.0]}
    return xr.Dataset(
        {
            "lai": xr.DataArray([[[value]]], coords=coords, dims=coords),
            "weighted_subcell_days": xr.DataArray(
                [[[support]]], coords=coords, dims=coords
            ),
        },
        attrs={"year": year, "month": month},
    )


def test_dynamic_continuity_and_static_support_weighting():
    inputs = []
    for year, value, support in ((2003, 2.0, 1.0), (2004, 8.0, 3.0)):
        for month in range(1, 13):
            inputs.append(_monthly(year, month, value, support))
    dynamic = assemble_dynamic_monthly(inputs, variable="lai")
    assert dynamic.sizes["time"] == 24
    static = static_monthly_climatology(dynamic, variable="lai")
    assert static.sizes["month"] == 12
    assert np.isclose(static.lai.sel(month=1).item(), 6.5)


def test_dynamic_rejects_missing_month():
    inputs = [_monthly(2003, 1, 1.0, 1.0), _monthly(2003, 3, 1.0, 1.0)]
    try:
        assemble_dynamic_monthly(inputs, variable="lai")
    except ValueError as error:
        assert "missing months" in str(error)
    else:
        raise AssertionError("Missing month was accepted")
