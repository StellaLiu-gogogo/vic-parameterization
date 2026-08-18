import netCDF4
import numpy as np
import yaml

from vic_parameter.root_zeng import (
    cumulative_root_fraction,
    fractions_for_soil_layers,
    write_zeng_root_product,
)


def test_cumulative_boundary_and_monotonicity():
    depth = np.array([0.0, 0.1, 1.0, 5.0])
    y = cumulative_root_fraction(depth, 6.706, 2.175)
    assert y[0] == 0.0
    assert np.all(np.diff(y) > 0)
    assert y[-1] < 1.0


def test_layer_fractions_are_normalized_after_soil_truncation():
    fractions = fractions_for_soil_layers([0.1, 0.3, 0.6], 7.344, 1.303)
    np.testing.assert_allclose(fractions.sum(), 1.0)
    assert np.all(fractions > 0)


def test_spatial_soil_profiles_supported():
    depths = np.array([[0.1, 0.1], [0.3, 0.5], [0.6, 1.4]])
    fractions = fractions_for_soil_layers(depths, 10.74, 2.608)
    assert fractions.shape == depths.shape
    np.testing.assert_allclose(fractions.sum(axis=0), 1.0)


def test_global_writer_uses_soil_layers_and_zeroes_excluded_classes(tmp_path):
    soil_path = tmp_path / "soil.nc"
    contract_path = tmp_path / "contract.yaml"
    output_path = tmp_path / "root.nc"
    with netCDF4.Dataset(soil_path, "w") as soil:
        soil.createDimension("nlayer", 3)
        soil.createDimension("lat", 2)
        soil.createDimension("lon", 2)
        soil.createVariable("lat", "f4", ("lat",))[:] = [0, 1]
        soil.createVariable("lon", "f4", ("lon",))[:] = [10, 11]
        soil.createVariable("run_cell", "i4", ("lat", "lon"))[:] = [[1, 1], [0, 1]]
        soil.createVariable("depth", "f4", ("nlayer", "lat", "lon"))[:] = np.array(
            [[[0.1] * 2] * 2, [[0.3] * 2] * 2, [[0.6] * 2] * 2]
        )
    coefficients = {
        k: ({"excluded": True} if k in (11, 14) else {"a_m-1": 6.0, "b_m-1": 2.0})
        for k in range(1, 15)
    }
    contract_path.write_text(
        yaml.safe_dump(
            {
                "schema_version": 1,
                "product_id": "test",
                "equation": {"normalization": "test"},
                "coefficients": coefficients,
            }
        )
    )
    write_zeng_root_product(soil_path, output_path, contract_path, y_chunk=1)
    with netCDF4.Dataset(output_path) as root:
        np.testing.assert_allclose(root["root_depth"][0, :, 0, 0], [0.1, 0.3, 0.6])
        np.testing.assert_allclose(root["root_fract"][0, :, 0, 0].sum(), 1.0)
        np.testing.assert_allclose(root["root_depth"][13, :, 0, 0], 0.0)
        np.testing.assert_allclose(root["root_fract"][13, :, 0, 0], 0.0)
        assert np.ma.is_masked(root["root_depth"][0, 0, 1, 0])
