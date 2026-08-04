import numpy as np
import pytest

from vic_parameter.routing_validation import (
    accumulate_upstream_area,
    haversine_km,
    match_station_to_network,
)


def test_accumulation_handles_branches_and_self_terminal():
    result = accumulate_upstream_area(
        np.array([2, 2, 3, 3]), np.array([1.0, 2.0, 3.0, 4.0])
    )
    assert result.tolist() == [1.0, 2.0, 6.0, 10.0]


def test_accumulation_rejects_nonself_cycle():
    with pytest.raises(ValueError, match="cycle"):
        accumulate_upstream_area(np.array([1, 0]), np.ones(2))


def test_haversine_wraps_dateline():
    assert haversine_km(179.9, 0.0, -179.9, 0.0) < 23


def test_station_match_separates_nearest_and_best_area():
    result = match_station_to_network(
        0.0,
        0.0,
        1000.0,
        np.array([0.05, 0.1, 2.0]),
        np.zeros(3),
        np.array([100.0, 950.0, 1000.0]),
        stream_threshold_km2=100.0,
        search_radius_km=20.0,
    )
    assert result["nearest_index"] == 0
    assert result["matched_index"] == 1
    assert result["relative_area_error"] == pytest.approx(-0.05)
