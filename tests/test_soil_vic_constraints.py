import numpy as np
import xarray as xr

from vic_parameter.soil.vic_constraints import apply_vic_moisture_constraints


def test_vic_constraints_use_bounded_wcr_and_explicit_unused_phi_zero():
    shape = (3, 1, 1)
    dataset = xr.Dataset(
        {
            "active_mask": (("lat", "lon"), [[1]]),
            "soil_parameter_source_flag": (("depth", "lat", "lon"), np.array([1, 4, 4]).reshape(shape)),
            "Wpwp_FRACT": (("depth", "lat", "lon"), np.array([0.4, 0.2, 0.0]).reshape(shape)),
            "Wcr_FRACT": (("depth", "lat", "lon"), np.array([0.35, 0.3, 0.0]).reshape(shape)),
            "Wfc_FRACT": (("depth", "lat", "lon"), np.array([0.6, 0.5, 0.0]).reshape(shape)),
            "phi_s": (("depth", "lat", "lon"), np.array([1.0, -9999.0, -9999.0]).reshape(shape)),
            "porosity": (("depth", "lat", "lon"), np.full(shape, 0.5)),
            "resid_moist": (("depth", "lat", "lon"), np.array([0.21, 0.05, 0.05]).reshape(shape)),
        },
        coords={"depth": range(3), "lat": [45.0], "lon": [0.0]},
    )
    defaults = {"defaults": {"temperate": {"Wpwp_FRACT": [0.1, 0.2, 0.3], "Wfc_FRACT": [0.5, 0.6, 0.7]}}}
    output = apply_vic_moisture_constraints(dataset, defaults)
    np.testing.assert_allclose(output.Wpwp_FRACT[:, 0, 0], [0.420002, 0.2, 0.3])
    np.testing.assert_allclose(output.Wcr_FRACT[:, 0, 0], [0.5460006, 0.3, 0.58])
    np.testing.assert_allclose(output.phi_s[:, 0, 0], [1.0, 0.0, 0.0])
    assert output.soil_parameter_source_flag.values[2, 0, 0] == 5
    assert output.attrs["vic_wilting_raised_above_residual_count"] == 1
    assert output.attrs["vic_critical_moisture_raised_above_wilting_count"] == 0


def test_vic_constraints_raise_critical_moisture_above_wilting():
    shape = (3, 1, 1)
    dataset = xr.Dataset(
        {
            "active_mask": (("lat", "lon"), [[1]]),
            "soil_parameter_source_flag": (
                ("depth", "lat", "lon"), np.full(shape, 4, dtype=np.uint8)
            ),
            "Wpwp_FRACT": (("depth", "lat", "lon"), np.full(shape, 0.3)),
            "Wcr_FRACT": (("depth", "lat", "lon"), np.full(shape, 0.2)),
            "Wfc_FRACT": (("depth", "lat", "lon"), np.full(shape, 0.6)),
            "phi_s": (("depth", "lat", "lon"), np.full(shape, 1.0)),
            "porosity": (("depth", "lat", "lon"), np.full(shape, 0.5)),
            "resid_moist": (("depth", "lat", "lon"), np.full(shape, 0.05)),
        },
        coords={"depth": range(3), "lat": [45.0], "lon": [0.0]},
    )
    defaults = {"defaults": {}}

    output = apply_vic_moisture_constraints(dataset, defaults)

    assert np.all(output.Wcr_FRACT.values > output.Wpwp_FRACT.values)
    assert np.all(output.Wcr_FRACT.values <= output.Wfc_FRACT.values)
    assert output.attrs["vic_critical_moisture_raised_above_wilting_count"] == 3
