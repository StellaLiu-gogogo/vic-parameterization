import numpy as np
import pytest

from vic_parameter.routing_upscale import (
    grid_cell_id,
    match_grid_coordinate,
    select_mainstem_anchor,
    trace_anchor_to_next_coarse_cell,
    trace_anchors_vectorized,
    verified_dateline_links,
)


def test_select_mainstem_anchor_uses_largest_accumulation():
    accumulation = np.array([[1, 4], [7, 3]], dtype=np.uint32)
    assert select_mainstem_anchor(accumulation) == (1, 0)


def test_select_mainstem_anchor_excludes_nodata():
    accumulation = np.array([[1, 999], [7, 3]], dtype=np.uint32)
    assert select_mainstem_anchor(accumulation, nodata=999) == (1, 0)


def test_select_mainstem_anchor_rejects_empty_valid_set():
    with pytest.raises(ValueError):
        select_mainstem_anchor(np.full((2, 2), 999), nodata=999)


def test_trace_crosses_into_eastern_coarse_cell():
    direction = np.ones((4, 6), dtype=np.uint8)
    result = trace_anchor_to_next_coarse_cell(
        direction,
        start_row=1,
        start_col=1,
        factor_y=2,
        factor_x=2,
    )
    assert result.status == "crossed"
    assert (result.source_coarse_row, result.source_coarse_col) == (0, 0)
    assert (result.target_coarse_row, result.target_coarse_col) == (0, 1)
    assert result.fine_steps == 1


def test_trace_wraps_across_date_line():
    direction = np.full((2, 4), 16, dtype=np.uint8)
    result = trace_anchor_to_next_coarse_cell(
        direction,
        start_row=0,
        start_col=0,
        factor_y=2,
        factor_x=2,
        periodic_longitude=True,
    )
    assert result.status == "crossed"
    assert result.target_coarse_col == 1
    assert result.exit_fine_col == 3


def test_sink_is_a_coarse_self_link():
    direction = np.zeros((2, 2), dtype=np.uint8)
    result = trace_anchor_to_next_coarse_cell(
        direction,
        start_row=0,
        start_col=0,
        factor_y=2,
        factor_x=2,
    )
    assert result.status == "sink"
    assert result.target_coarse_row == result.source_coarse_row
    assert result.target_coarse_col == result.source_coarse_col


def test_fine_loop_is_detected():
    direction = np.array([[1, 16], [0, 0]], dtype=np.uint8)
    result = trace_anchor_to_next_coarse_cell(
        direction,
        start_row=0,
        start_col=0,
        factor_y=2,
        factor_x=2,
    )
    assert result.status == "fine_loop"


def test_strict_grid_cell_id_is_one_based_row_major():
    assert grid_cell_id(2, 3, 10) == 24


def test_match_grid_coordinate_rejects_missing_coordinate():
    with pytest.raises(ValueError, match="matched 0"):
        match_grid_coordinate(np.array([-0.5, 0.5]), 0.0)


def test_verified_dateline_links_only_accepts_clear_periodic_records():
    latitude = np.array([65.0, 66.0])
    longitude = np.array([-179.5, -178.5, 178.5, 179.5])
    records = [
        {
            "lat": "65",
            "lon": "179.5",
            "best_target_lat": "65",
            "best_target_lon": "-179.5",
            "best_is_periodic_wrap": "1",
            "clear_downhill_wrap_candidate": "1",
        },
        {
            "lat": "66",
            "lon": "-179.5",
            "best_target_lat": "66",
            "best_target_lon": "179.5",
            "best_is_periodic_wrap": "1",
            "clear_downhill_wrap_candidate": "0",
        },
    ]
    assert verified_dateline_links(latitude, longitude, records) == [(0, 3, 0, 0)]


def test_vectorized_trace_matches_cross_sink_and_wrap_on_synthetic_grid():
    direction = np.zeros((4, 6), dtype=np.uint8)
    direction[0, 1] = 1  # east, crosses from coarse col 0 to 1
    direction[2, 0] = 16  # west, wraps to final coarse column
    rows, cols, steps, status = trace_anchors_vectorized(
        direction,
        np.array([0, 1, 2]),
        np.array([1, 3, 0]),
        factor_y=2,
        factor_x=2,
        periodic_longitude=True,
    )
    np.testing.assert_array_equal(rows, [0, 0, 1])
    np.testing.assert_array_equal(cols, [1, 1, 2])
    np.testing.assert_array_equal(steps, [1, 0, 1])
    np.testing.assert_array_equal(status, [1, 0, 1])


def test_vectorized_trace_optionally_returns_fine_exit_coordinates():
    direction = np.zeros((4, 4), dtype=np.uint8)
    direction[0, 0] = 1
    result = trace_anchors_vectorized(
        direction,
        np.array([0]),
        np.array([0]),
        factor_y=1,
        factor_x=1,
        return_exit=True,
    )
    assert len(result) == 6
    np.testing.assert_array_equal(result[4], [0])
    np.testing.assert_array_equal(result[5], [1])


def test_vectorized_trace_reports_invalid_nodata_and_latitude_edge():
    direction = np.array([[64, 255, 9]], dtype=np.uint8)
    rows, cols, _, status = trace_anchors_vectorized(
        direction,
        np.array([0, 0, 0]),
        np.array([0, 1, 2]),
        factor_y=1,
        factor_x=1,
    )
    np.testing.assert_array_equal(rows, [0, 0, 0])
    np.testing.assert_array_equal(cols, [0, 1, 2])
    np.testing.assert_array_equal(status, [4, 2, 3])
