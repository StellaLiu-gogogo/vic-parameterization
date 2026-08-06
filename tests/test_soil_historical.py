import numpy as np

from vic_parameter.soil.historical import (
    append_fixed_storage_layer,
    fixed_storage_layer_depth_m,
    map_nijssen_effective_depth,
)


def test_fixed_storage_depth_closes_to_100_mm():
    porosity = np.array([0.4, 0.5, 0.55])
    depth = fixed_storage_layer_depth_m(porosity)
    np.testing.assert_allclose(depth * porosity * 1000.0, 100.0)


def test_append_third_layer_copies_subsoil():
    values = np.array([[1.0, 2.0], [3.0, 4.0]])
    actual = append_fixed_storage_layer(values, axis=0)
    np.testing.assert_allclose(actual, [[1.0, 2.0], [3.0, 4.0], [3.0, 4.0]])


def test_map_nijssen_depth_inherits_parent_and_recomputes_bottom_storage():
    rows = np.array(
        [(0.25, -179.75, 0.3, 1.7), (0.25, 179.75, 0.3, 4.0)],
        dtype=[("lat", "f8"), ("lon", "f8"), ("depth[1]", "f8"), ("depth[2]", "f8")],
    )
    porosity = np.array([[0.4, 0.5, 0.45]])
    depth, present = map_nijssen_effective_depth(
        rows,
        target_lat=np.array([0.0416666667]),
        target_lon=np.array([-179.9583333333, 179.9583333333, 0.0416666667]),
        bottom_porosity=porosity,
    )
    np.testing.assert_array_equal(present, [[True, True, False]])
    np.testing.assert_allclose(depth[1, 0, :2], [1.7, 4.0])
    np.testing.assert_allclose(depth[2, 0, :2] * porosity[0, :2] * 1000.0, 100.0)
    assert np.isnan(depth[:, 0, 2]).all()


def test_map_nijssen_depth_rejects_nonphysical_porosity():
    rows = np.array(
        [(0.25, 0.25, 0.3, 1.7)],
        dtype=[("lat", "f8"), ("lon", "f8"), ("depth[1]", "f8"), ("depth[2]", "f8")],
    )
    with np.testing.assert_raises_regex(ValueError, "within"):
        map_nijssen_effective_depth(rows, np.array([0.1]), np.array([0.1]), np.array([[1.0]]))
