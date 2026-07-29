import numpy as np
import pytest

from vic_parameter.routing_upscale import (
    select_mainstem_anchor,
    trace_anchor_to_next_coarse_cell,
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
