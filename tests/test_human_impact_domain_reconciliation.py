import numpy as np

from vic_parameter.human_impact.domain_reconciliation import (
    compose_gap_cells,
    nearest_composition,
    normalize_composition,
)


def test_normalize_removes_open_water_denominator_effect():
    values = np.array([[[0.35]], [[0.25]]], dtype=np.float32)
    result, support = normalize_composition(values)
    assert support.item()
    assert np.allclose(result[:, 0, 0], [0.35 / 0.6, 0.25 / 0.6])


def test_compose_gap_cells_preserves_crop_and_closure():
    natural = np.zeros((13, 2), dtype=np.float32)
    natural[9] = [3, 1]
    natural[12] = [1, 3]
    crop = np.array([[0.2, 0], [0.1, 0], [0.1, 0]], dtype=np.float32)
    result = compose_gap_cells(natural, crop)
    assert np.allclose(result.sum(axis=0), 1)
    assert np.allclose(result[[11, 13, 14], 0], [0.2, 0.1, 0.1])
    assert np.allclose(result[[9, 15], 0], [0.45, 0.15])
    assert np.allclose(result[[9, 15], 1], [0.25, 0.75])


def test_nearest_composition_wraps_across_antimeridian():
    composition = np.zeros((1, 1, 3), dtype=np.float32)
    composition[0, 0] = [1, 2, 3]
    sampled, distance = nearest_composition(
        composition,
        np.array([[True, False, True]]),
        np.array([[False, True, False]]),
        np.array([0.0]),
        np.array([-179.9, 179.9, 100.0]),
    )
    assert sampled[0, 0] == 1
    assert distance[0] < 30
