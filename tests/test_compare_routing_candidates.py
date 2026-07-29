import numpy as np

from tools.compare_routing_candidates import numeric_summary


def test_numeric_summary_respects_active_and_finite():
    values = np.array([[1.0, 2.0], [np.nan, 100.0]])
    active = np.array([[True, True], [True, False]])
    summary = numeric_summary(values, active)
    assert summary["minimum"] == 1.0
    assert summary["median"] == 1.5
    assert summary["maximum"] == 2.0


def test_numeric_summary_empty_selection():
    values = np.array([[np.nan]])
    active = np.array([[True]])
    assert numeric_summary(values, active) == {}
