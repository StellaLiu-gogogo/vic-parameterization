import numpy as np

from vic_parameter.vegetation_gapfill import (
    FLAG_BARE_RULE,
    FLAG_MEANINGS,
    FLAG_GLOBAL_CLASS_MONTH,
    FLAG_GRID_CLIMATOLOGY,
    FLAG_INACTIVE,
    FLAG_NEIGHBOUR_SAME_CLASS,
    FLAG_ORIGINAL,
    FLAG_USABLE_FALLBACK,
    fill_class_month,
    neighbour_same_class_mean,
)

from tools.gapfill_global_vegetation import _hybrid_climatology, _hybrid_observation


def test_hierarchy_and_inactive_cells():
    observed = np.full((4, 4), np.nan)
    climate = np.full((4, 4), np.nan)
    observed[0, 0] = 0.2
    climate[0, 0] = 0.3
    climate[0, 1] = 0.4
    active = np.ones((4, 4), bool)
    active[2, 2] = False
    result, flag = fill_class_month(
        observed, climate, active, limits=(0.0, 1.0)
    )
    assert result[0, 0] == np.float32(0.2)
    assert flag[0, 0] == FLAG_ORIGINAL
    assert result[0, 1] == np.float32(0.4)
    assert flag[0, 1] == FLAG_GRID_CLIMATOLOGY
    assert flag[0, 2] == FLAG_NEIGHBOUR_SAME_CLASS
    assert flag[3, 2] == FLAG_GLOBAL_CLASS_MONTH
    assert flag[2, 2] == FLAG_INACTIVE


def test_bare_rule_overrides_observation():
    result, flag = fill_class_month(
        np.array([[0.7]], dtype="f4"),
        np.array([[0.8]], dtype="f4"),
        np.array([[True]]),
        limits=(0.0, 10.0),
        bare_value=0.0,
    )
    assert result.item() == 0
    assert flag.item() == FLAG_BARE_RULE


def test_neighbour_longitude_wraps_but_latitude_does_not():
    values = np.full((3, 4), np.nan, dtype="f4")
    values[1, 0] = 2
    eligible = np.ones_like(values, dtype=bool)
    means = neighbour_same_class_mean(values, eligible)
    assert means[1, -1] == 2
    values[:] = np.nan
    values[0, 1] = 4
    means = neighbour_same_class_mean(values, eligible)
    assert np.isnan(means[-1, 1])


class _FakeVariable:
    def __init__(self, values):
        self.values = np.asarray(values)

    def __getitem__(self, key):
        return self.values[key]


class _FakeDataset(dict):
    dimensions = {"lat": range(1), "lon": range(2)}


def test_hybrid_uses_strict_then_usable_and_weighted_climatology():
    shape = (240, 1, 1, 2)
    strict = np.full(shape, np.nan, dtype="f4")
    usable = np.full(shape, np.nan, dtype="f4")
    strict_support = np.full(shape, np.nan, dtype="f4")
    usable_support = np.full(shape, np.nan, dtype="f4")
    strict[0, 0, 0] = [2, np.nan]
    usable[0, 0, 0] = [9, 4]
    strict_support[0, 0, 0] = [2, np.nan]
    usable_support[0, 0, 0] = [10, 1]
    strict[12, 0, 0] = [6, np.nan]
    usable[12, 0, 0] = [8, 8]
    strict_support[12, 0, 0] = [6, np.nan]
    usable_support[12, 0, 0] = [10, 3]
    dataset = _FakeDataset({
        "lai_strict": _FakeVariable(strict),
        "lai_usable": _FakeVariable(usable),
        "weighted_subcell_days_strict": _FakeVariable(strict_support),
        "weighted_subcell_days_usable": _FakeVariable(usable_support),
    })
    observed, fallback = _hybrid_observation(dataset, "lai", 0, (0,))
    assert np.allclose(observed, [[2, 4]])
    assert np.array_equal(fallback, [[False, True]])
    climate = _hybrid_climatology(dataset, "lai", 0, (0,))
    assert np.allclose(climate, [[5, 7]])
    assert FLAG_USABLE_FALLBACK in FLAG_MEANINGS


def test_hybrid_support_weights_merged_lctype2_classes():
    shape = (240, 2, 1, 1)
    strict = np.full(shape, np.nan, dtype="f4")
    usable = np.full(shape, np.nan, dtype="f4")
    strict_support = np.full(shape, np.nan, dtype="f4")
    usable_support = np.full(shape, np.nan, dtype="f4")
    strict[0, :, 0, 0] = [2, 8]
    strict_support[0, :, 0, 0] = [3, 1]
    dataset = _FakeDataset({
        "lai_strict": _FakeVariable(strict),
        "lai_usable": _FakeVariable(usable),
        "weighted_subcell_days_strict": _FakeVariable(strict_support),
        "weighted_subcell_days_usable": _FakeVariable(usable_support),
    })
    observed, fallback = _hybrid_observation(dataset, "lai", 0, (0, 1))
    assert np.allclose(observed, [[3.5]])
    assert not fallback.any()
