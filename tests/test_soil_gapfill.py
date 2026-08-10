import numpy as np
import xarray as xr

from vic_parameter.soil.gapfill import audit_gapfill, fill_soilgrids_from_fao_wise


def test_gapfill_uses_fao_texture_but_continuous_ptf():
    coords_sg = {"depth": range(3), "lat": [0.5], "lon": [0.5]}
    shape = (3, 1, 1)
    variables = (
        "cosby_b", "expt", "Ksat", "porosity", "phi_s", "theta_fc", "theta_wp",
        "bubble", "quartz", "sand_percent", "silt_percent", "clay_percent",
        "bulk_density", "Wfc_FRACT", "Wpwp_FRACT", "Wcr_FRACT",
        "resid_moist",
    )
    soilgrids = xr.Dataset(
        {name: (("depth", "lat", "lon"), np.full(shape, np.nan)) for name in variables},
        coords=coords_sg,
    )
    fao = xr.Dataset(
        {
            "sand": (("nlayer", "lat", "lon"), np.full(shape, 40.0)),
            "silt": (("nlayer", "lat", "lon"), np.full(shape, 40.0)),
            "clay": (("nlayer", "lat", "lon"), np.full(shape, 20.0)),
            "bulk_density": (("nlayer", "lat", "lon"), np.full(shape, 1300.0)),
            "active_mask": (("lat", "lon"), [[1]]),
        },
        coords={"nlayer": range(3), "lat": [0.5], "lon": [0.5]},
    )
    output = fill_soilgrids_from_fao_wise(soilgrids, fao)
    assert np.all(output.soil_parameter_source_flag == 2)
    assert np.all(output.Ksat > 0)
    assert np.all(output.resid_moist > 0)
    np.testing.assert_allclose(output.Wcr_FRACT, 0.7 * output.theta_fc / output.porosity)
    audit = audit_gapfill(output)
    assert audit["complete_for_active_tile"]


def test_gapfill_can_use_bounded_nearest_texture():
    shape = (3, 1, 2)
    variables = (
        "cosby_b", "expt", "Ksat", "porosity", "phi_s", "theta_fc", "theta_wp",
        "bubble", "quartz", "sand_percent", "silt_percent", "clay_percent",
        "bulk_density", "Wfc_FRACT", "Wpwp_FRACT", "Wcr_FRACT",
        "resid_moist",
    )
    soilgrids = xr.Dataset(
        {name: (("depth", "lat", "lon"), np.full(shape, np.nan)) for name in variables},
        coords={"depth": range(3), "lat": [0.5], "lon": [0.5, 1.5]},
    )
    valid_missing = np.array([40.0, np.nan]).reshape(1, 1, 2)
    fao = xr.Dataset(
        {
            "sand": (("nlayer", "lat", "lon"), np.repeat(valid_missing, 3, axis=0)),
            "silt": (("nlayer", "lat", "lon"), np.repeat(valid_missing, 3, axis=0)),
            "clay": (("nlayer", "lat", "lon"), np.repeat(np.array([20.0, np.nan]).reshape(1, 1, 2), 3, axis=0)),
            "bulk_density": (("nlayer", "lat", "lon"), np.repeat(np.array([1300.0, np.nan]).reshape(1, 1, 2), 3, axis=0)),
            "active_mask": (("lat", "lon"), [[1, 1]]),
        },
        coords={"nlayer": range(3), "lat": [0.5], "lon": [0.5, 1.5]},
    )
    output = fill_soilgrids_from_fao_wise(
        soilgrids, fao, maximum_nearest_distance_degrees=1.0
    )
    assert np.all(output.soil_parameter_source_flag[:, :, 0] == 2)
    assert np.all(output.soil_parameter_source_flag[:, :, 1] == 3)
