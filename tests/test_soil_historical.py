import numpy as np

from vic_parameter.soil.historical import (
    append_fixed_storage_layer,
    fixed_storage_layer_depth_m,
)


def test_fixed_storage_depth_closes_to_100_mm():
    porosity = np.array([0.4, 0.5, 0.55])
    depth = fixed_storage_layer_depth_m(porosity)
    np.testing.assert_allclose(depth * porosity * 1000.0, 100.0)


def test_append_third_layer_copies_subsoil():
    values = np.array([[1.0, 2.0], [3.0, 4.0]])
    actual = append_fixed_storage_layer(values, axis=0)
    np.testing.assert_allclose(actual, [[1.0, 2.0], [3.0, 4.0], [3.0, 4.0]])
