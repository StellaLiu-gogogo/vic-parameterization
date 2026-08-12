import numpy as np

from tools.diagnose_albedo_vic14_neighbor_availability import (
    chord_to_km,
    cumulative_weighted_counts,
    lonlat_to_unit_xyz,
)


def test_spherical_distance_wraps_across_dateline():
    points = lonlat_to_unit_xyz(np.array([179.0, -179.0]), np.array([0.0, 0.0]))
    distance = chord_to_km(np.linalg.norm(points[0] - points[1]))
    assert 220 < distance < 225


def test_weighted_neighbor_threshold_counts_occurrences():
    distances = np.array([10.0, 60.0, 300.0])
    weights = np.array([2, 3, 5])
    result = cumulative_weighted_counts(distances, weights, np.array([25.0, 100.0, 500.0]))
    assert result.tolist() == [2, 5, 10]
