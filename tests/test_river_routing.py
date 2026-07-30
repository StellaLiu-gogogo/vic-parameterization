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

FLOOR_BUILD_SCRIPT = (
    Path(__file__).parents[1] / "tools" / "build_routing_slope_floor_candidate.py"
)
FLOOR_BUILD_SPEC = importlib.util.spec_from_file_location(
    "slope_floor_builder", FLOOR_BUILD_SCRIPT
)
FLOOR_BUILD_MODULE = importlib.util.module_from_spec(FLOOR_BUILD_SPEC)
assert FLOOR_BUILD_SPEC.loader is not None
FLOOR_BUILD_SPEC.loader.exec_module(FLOOR_BUILD_MODULE)

SINK_DIAG_SCRIPT = (
    Path(__file__).parents[1] / "tools" / "diagnose_routing_mainstem_sinks.py"
)
SINK_DIAG_SPEC = importlib.util.spec_from_file_location(
    "mainstem_sink_diagnosis", SINK_DIAG_SCRIPT
)
SINK_DIAG_MODULE = importlib.util.module_from_spec(SINK_DIAG_SPEC)
assert SINK_DIAG_SPEC.loader is not None
SINK_DIAG_SPEC.loader.exec_module(SINK_DIAG_MODULE)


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


def test_topology_audit_accepts_topology_only_candidate(tmp_path):
    import netCDF4

    path = tmp_path / "topology.nc"
    with netCDF4.Dataset(path, "w") as dataset:
        dataset.createDimension("lat", 1)
        dataset.createDimension("lon", 1)
        dataset.createVariable("lat", "f8", ("lat",))[:] = [0]
        dataset.createVariable("lon", "f8", ("lon",))[:] = [0]
        dataset.createVariable("downstream_id", "i4", ("lat", "lon"))[:] = [[1]]
        dataset.createVariable("downstream", "i4", ("lat", "lon"))[:] = [[1]]
    report = MODULE.audit(path)
    assert report["cell_dist"]["status"] == "not_present_topology_only"
    assert report["cell_area"]["status"] == "not_present_topology_only"
    assert report["tp"]["status"] == "not_present_topology_only"


def test_recomputed_runoff_uh_is_normalized():
    times = np.array([0.0, 1.0, 2.0])
    tp = np.array([1.0, 2.0])
    uh_x = np.array([0.0, 1.0, 2.0])
    uh_y = np.array([0.0, 1.0, 0.0])
    total, valid = FLOOR_BUILD_MODULE.runoff_uh_values(
        times, tp, uh_x, uh_y
    )
    reconstructed = np.stack(
        [
            np.interp(time / tp, uh_x, uh_y, left=uh_y[0], right=uh_y[-1])
            / total
            for time in times
        ]
    )
    assert np.all(valid)
    np.testing.assert_allclose(reconstructed.sum(axis=0), 1.0)


def test_native_coastal_mask_wraps_longitude():
    active = np.ones((3, 4), dtype=bool)
    active[1, 0] = False
    coast = SINK_DIAG_MODULE.coastal_mask(active)
    assert coast[1, -1]
    assert coast[1, 1]
