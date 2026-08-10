import numpy as np
import xarray as xr

from vic_parameter.soil.soilgrids import (
    build_cosby_intermediate_tile,
    close_texture_fractions,
    decode_bulk_density_cg_cm3,
)


def test_texture_closure_normalizes_small_independent_prediction_error():
    sand, silt, clay, error = close_texture_fractions(410.0 / 10, 390.0 / 10, 210.0 / 10)
    np.testing.assert_allclose(sand + silt + clay, 100.0)
    np.testing.assert_allclose(error, 1.0)


def test_texture_closure_masks_large_error():
    sand, silt, clay, error = close_texture_fractions(20.0, 20.0, 20.0)
    assert np.isnan(sand)
    assert np.isnan(silt)
    assert np.isnan(clay)
    assert error == -40.0


def test_bulk_density_units():
    np.testing.assert_allclose(decode_bulk_density_cg_cm3(np.array([120.0])), [1200.0])


def test_build_soilgrids_tile_produces_three_layer_intermediate():
    shape = (6, 2, 2)
    predictors = xr.Dataset(
        {
            "sand": (("depth", "y", "x"), np.full(shape, 400.0)),
            "silt": (("depth", "y", "x"), np.full(shape, 400.0)),
            "clay": (("depth", "y", "x"), np.full(shape, 200.0)),
            "bdod": (("depth", "y", "x"), np.full(shape, 130.0)),
        },
        coords={"depth": np.arange(6), "y": [0, 1], "x": [0, 1]},
    )
    output = build_cosby_intermediate_tile(predictors)
    assert output.sizes["depth"] == 3
    assert output.attrs["not_a_complete_vic_parameter_file"] == "true"
    assert np.all(output["Ksat"] > 0)
    assert np.all(output["porosity"] > output["theta_fc"])
    assert np.all(output["theta_fc"] > output["theta_wp"])
    assert np.all(output["resid_moist"] > 0)
    assert np.all(output["theta_wp"] > output["resid_moist"])
    expected = output.porosity * (1_000_000.0 / output.phi_s) ** (
        -1.0 / output.cosby_b
    )
    np.testing.assert_allclose(output.resid_moist, expected)
    np.testing.assert_allclose(output["bulk_density"], 1300.0)
