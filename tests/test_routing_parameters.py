import numpy as np

from vic_parameter.routing_parameters import (
    grid_metrics,
    inflow_unit_hydrograph,
    link_distances,
    runoff_unit_hydrograph,
    time_to_peak,
)


def test_topology_metrics_follow_strict_d8_and_outlet_rules():
    lat = np.array([0.0, 1.0])
    lon = np.array([0.0, 1.0, 2.0])
    ids = np.arange(1, 7, dtype=np.int32).reshape(2, 3)
    downstream = np.array([[2, 6, 3], [4, 5, 6]], dtype=np.int32)
    distance, area = link_distances(ids, downstream, lat, lon)
    zonal, meridional, diagonal, area_by_lat = grid_metrics(lat, lon)
    assert distance[0, 0] == zonal[0]
    assert distance[0, 1] == diagonal[0]
    assert distance[0, 2] == zonal[0]  # self-link convention
    assert distance[1, 0] == zonal[1]
    np.testing.assert_allclose(area[:, 0], area_by_lat)


def test_zero_only_reproduces_legacy_but_floor_caps_tiny_slopes():
    distance = np.array([9000.0, 9000.0, 9000.0])
    slope = np.array([0.0, 1.0e-20, 1.0e-5])
    legacy = time_to_peak(distance, slope, zero_only=True)
    floored = time_to_peak(distance, slope, zero_only=False)
    assert legacy[0] == legacy[2]
    assert legacy[1] > legacy[0] * 1.0e4
    np.testing.assert_allclose(floored, np.repeat(floored[0], 3))


def test_both_unit_hydrographs_normalize_per_cell():
    times = np.array([0.0, 3600.0, 7200.0, 10800.0])
    uh_x = np.array([0.0, 1.0, 2.0, 4.0])
    uh_y = np.array([0.0, 1.0, 0.5, 0.0])
    runoff = runoff_unit_hydrograph(times, np.array([3000.0, 5000.0]), uh_x, uh_y)
    inflow = inflow_unit_hydrograph(times, np.array([5000.0, 9000.0]))
    np.testing.assert_allclose(runoff.sum(axis=0), 1.0)
    np.testing.assert_allclose(inflow.sum(axis=0), 1.0)
