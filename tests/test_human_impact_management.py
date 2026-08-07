import numpy as np

from vic_parameter.human_impact.management import management_fractions


def test_management_fractions_close_only_where_mirca_has_support():
    result = management_fractions(
        np.array([[2.0, 0.0, 0.0]], dtype=np.float32),
        np.array([[1.0, 4.0, 0.0]], dtype=np.float32),
    )
    np.testing.assert_allclose(result["irrigated_fraction"][0, :2], [2 / 3, 0])
    np.testing.assert_allclose(result["rainfed_fraction"][0, :2], [1 / 3, 1])
    assert np.isnan(result["irrigated_fraction"][0, 2])
    np.testing.assert_array_equal(result["management_support"], [[1, 1, 0]])
