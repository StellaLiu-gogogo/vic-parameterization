import numpy as np
import pytest

from vic_parameter.terrain_acceptance import (
    boundary_active_cells,
    coordinate_indices,
    difference_statistics,
)


def test_coordinate_indices_extract_subset():
    source = np.array([-2.0, -1.0, 0.0, 1.0])
    np.testing.assert_array_equal(
        coordinate_indices(source, np.array([-1.0, 1.0])), [1, 3]
    )
    with pytest.raises(ValueError):
        coordinate_indices(source, np.array([0.5]))


def test_boundary_active_cells_marks_edge_not_interior():
    active = np.ones((5, 5), dtype=bool)
    boundary = boundary_active_cells(active)
    assert boundary.sum() == 10
    assert not boundary[2, 2]
    # Longitude wraps: the first and last columns are not artificial edges.
    assert not boundary[2, 0]
    assert not boundary[2, -1]


def test_boundary_active_cells_detects_internal_hole_across_dateline():
    active = np.ones((5, 5), dtype=bool)
    active[2, -1] = False
    boundary = boundary_active_cells(active)
    assert boundary[2, 0]


def test_difference_statistics():
    candidate = np.array([[1.0, 3.0], [5.0, 7.0]])
    reference = np.array([[1.0, 2.0], [4.0, 7.0]])
    stats = difference_statistics(
        candidate, reference, np.array([[True, True], [False, True]])
    )
    assert stats["shared_cells"] == 3
    assert stats["different_cells_exact"] == 1
    assert stats["max_absolute_difference"] == pytest.approx(1.0)
