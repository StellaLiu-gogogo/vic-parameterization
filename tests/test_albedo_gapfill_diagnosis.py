import numpy as np

from tools.diagnose_albedo_vic14_gapfill import classify


def test_gapfill_diagnosis_categories_are_exclusive_and_ordered():
    active = np.array([True, True, True, True, False])
    strict = np.array([0.2, np.nan, np.nan, np.nan, 0.2])
    usable = np.array([0.3, 0.3, np.nan, np.nan, 0.3])
    climate = np.array([0.4, 0.4, 0.4, np.nan, 0.4])

    result = classify(active, strict, usable, climate)

    assert result.tolist() == [1, 2, 3, 4, 0]


def test_gapfill_diagnosis_rejects_shape_mismatch():
    with np.testing.assert_raises(ValueError):
        classify(np.ones(2, dtype=bool), np.ones(1), np.ones(2), np.ones(2))
