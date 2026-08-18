import numpy as np

from tools.expand_version_a_option2_static_vegetation import unit_sphere


def test_unit_sphere_wraps_longitude():
    points = unit_sphere(np.array([0, 0]), np.array([179.9, -179.9]))
    assert np.linalg.norm(points[0] - points[1]) < 0.004
    assert np.allclose(np.linalg.norm(points, axis=1), 1)
