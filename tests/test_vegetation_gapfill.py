import numpy as np

from vic_parameter.vegetation_gapfill import (
    FLAG_BARE_RULE,
    FLAG_GLOBAL_CLASS_MONTH,
    FLAG_GRID_CLIMATOLOGY,
    FLAG_INACTIVE,
    FLAG_NEIGHBOUR_SAME_CLASS,
    FLAG_ORIGINAL,
    fill_class_month,
    neighbour_same_class_mean,
)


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
