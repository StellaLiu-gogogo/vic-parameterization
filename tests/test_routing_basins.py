import numpy as np
import pytest

from vic_parameter.routing_basins import (
    BasinRecord,
    TerminalClass,
    choose_basin_constrained_anchor,
    classify_terminal,
    is_downstream_transition,
    validate_basin_graph,
)


@pytest.fixture
def graph():
    return {
        10: BasinRecord(10, 20),
        20: BasinRecord(20, 30),
        30: BasinRecord(30, 0, coastal=True),
        40: BasinRecord(40, 0, endorheic=True),
    }


def test_graph_and_downstream_hops(graph):
    validate_basin_graph(graph)
    assert is_downstream_transition(10, 10, graph)
    assert is_downstream_transition(10, 20, graph)
    assert not is_downstream_transition(10, 30, graph)
    assert is_downstream_transition(10, 30, graph, max_hops=2)
    assert not is_downstream_transition(20, 10, graph)


def test_graph_rejects_cycle():
    cyclic = {1: BasinRecord(1, 2), 2: BasinRecord(2, 1)}
    with pytest.raises(ValueError, match="cycle"):
        validate_basin_graph(cyclic)


def test_terminal_classes(graph):
    assert classify_terminal(30, graph) == TerminalClass.COAST
    assert classify_terminal(40, graph) == TerminalClass.ENDOREIC
    assert classify_terminal(10, graph, lake_id=7) == TerminalClass.LAKE
    assert classify_terminal(10, graph) == TerminalClass.UNRESOLVED
    assert classify_terminal(999, graph) == TerminalClass.UNRESOLVED


def test_anchor_rejects_upstream_and_inactive_even_with_higher_acc(graph):
    chosen = choose_basin_constrained_anchor(
        accumulation=np.array([1000.0, 900.0, 800.0, 700.0]),
        basin_ids=np.array([20, 10, 10, 10]),
        target_basin_ids=np.array([10, 20, 20, 20]),
        crossed_active=np.array([True, False, True, True]),
        records=graph,
    )
    assert chosen == 2


def test_anchor_returns_none_without_valid_transition(graph):
    chosen = choose_basin_constrained_anchor(
        accumulation=np.array([10.0, 20.0]),
        basin_ids=np.array([20, 20]),
        target_basin_ids=np.array([10, 10]),
        crossed_active=np.array([True, True]),
        records=graph,
    )
    assert chosen is None
