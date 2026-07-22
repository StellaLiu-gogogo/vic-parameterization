import numpy as np
import xarray as xr

from vic_parameter.landcover import assemble_cv, cv_closure_report, expand_annual_cv_to_monthly


def _annual(year, fractions, valid):
    return xr.Dataset(
        {
            "class_fraction": (("land_cover_class", "lat", "lon"), np.asarray(fractions, dtype="float32")[:, None, None]),
            "valid_fraction": (("lat", "lon"), np.asarray([[valid]], dtype="float32")),
        },
        coords={"land_cover_class": np.arange(len(fractions)), "lat": [0.0], "lon": [0.0]},
        attrs={"year": year},
    )


def test_dynamic_normalization_and_static_coverage_weighting():
    dynamic, static = assemble_cv([
        _annual(2003, [0.2, 0.3], 0.5),
        _annual(2004, [0.1, 0.9], 1.0),
    ])
    assert np.allclose(dynamic.Cv.sel(year=2003).values[:, 0, 0], [0.4, 0.6])
    assert np.allclose(static.Cv.values[:, 0, 0], [0.2, 0.8])
    assert cv_closure_report(dynamic)["maximum_cv_closure_error"] < 1e-6


def test_landcover_rejects_missing_year():
    try:
        assemble_cv([_annual(2003, [1], 1), _annual(2005, [1], 1)])
    except ValueError as error:
        assert "missing years" in str(error)
    else:
        raise AssertionError("Missing land-cover year was accepted")


def test_monthly_interface_repeats_without_interpolation():
    dynamic, _ = assemble_cv([
        _annual(2003, [0.2, 0.8], 1.0),
        _annual(2004, [0.7, 0.3], 1.0),
    ])
    monthly = expand_annual_cv_to_monthly(dynamic)
    assert monthly.sizes["time"] == 24
    assert np.array_equal(monthly.Cv.isel(time=0), monthly.Cv.isel(time=11))
    assert not np.array_equal(monthly.Cv.isel(time=11), monthly.Cv.isel(time=12))
