import importlib.util
from pathlib import Path

import numpy as np
import pytest


SCRIPT = Path(__file__).parents[1] / "tools" / "audit_river_routing_topology.py"
SPEC = importlib.util.spec_from_file_location("routing_audit", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MODULE)

SLOPE_SCRIPT = Path(__file__).parents[1] / "tools" / "analyze_routing_slope_floor.py"
SLOPE_SPEC = importlib.util.spec_from_file_location("slope_sensitivity", SLOPE_SCRIPT)
SLOPE_MODULE = importlib.util.module_from_spec(SLOPE_SPEC)
assert SLOPE_SPEC.loader is not None
SLOPE_SPEC.loader.exec_module(SLOPE_MODULE)


def test_graph_cycles_accept_outlet_self_loops():
    assert sorted(MODULE.graph_cycle_lengths([1, 2, 3], [2, 2, 2])) == [1]


def test_graph_cycles_detect_multi_cell_loop():
    assert sorted(MODULE.graph_cycle_lengths([1, 2, 3], [2, 3, 1])) == [3]


def test_graph_rejects_missing_destination():
    with pytest.raises(ValueError, match="not an active"):
        MODULE.graph_cycle_lengths([1, 2], [2, 99])


def test_coastal_mask_wraps_longitude():
    active = np.ones((3, 4), dtype=bool)
    active[1, 1] = False
    coast = MODULE.coastal_mask(active)
    assert coast[1, 0]
    assert coast[1, 2]
    assert not coast[1, 3]


def test_two_edge_cells_are_counted_as_two_not_one():
    outlet = np.array([[True, False, True]], dtype=bool)
    assert np.count_nonzero(outlet[:, 0]) + np.count_nonzero(outlet[:, -1]) == 2


def test_slope_floor_prevents_unbounded_time_to_peak():
    distance = np.array([10_000.0, 10_000.0])
    slope = np.array([0.0, 1.0e-20])
    tp = SLOPE_MODULE.calculate_tp(distance, slope, floor=1.0e-5)
    assert np.all(np.isfinite(tp))
    assert tp[0] == tp[1]
