import numpy as np

from vic_parameter.basin_topology import (
    choose_topology_candidate,
    directed_cycles,
    external_lake_unresolved_mask,
    nonself_cycle_nodes,
    repair_topology_cycles,
)
from vic_parameter.routing_basins import BasinRecord


BASINS = {
    1: BasinRecord(1, 2),
    2: BasinRecord(2, 0, coastal=True),
    3: BasinRecord(3, 0, endorheic=True),
}


def choose(source_lake, target_lake, basin=1, status=(1, 1)):
    return choose_topology_candidate(
        accumulation=np.array([100, 90]),
        source_basin=np.array([basin, basin]),
        target_basin=np.array([basin, 2]),
        source_lake=np.array(source_lake),
        target_lake=np.array(target_lake),
        crossed_active=np.array([True, True]),
        trace_status=np.array(status),
        primary_index=0,
        basins=BASINS,
    )


def test_external_lake_uses_native_exit_and_never_silent_self():
    result = choose([7, 7], [7, 0])
    assert result.candidate_index == 0
    assert result.reason == "lake_internal_native_d8"
    result = choose([7, 7], [7, 0], status=(0, 1))
    assert result.candidate_index == 1
    assert result.reason == "lake_external_outlet_native_d8"
    result = choose([7, 7], [7, 0], status=(0, 0))
    assert result.candidate_index is None
    assert result.reason == "unresolved_external_lake_no_outlet"


def test_only_endorheic_lake_can_terminate():
    result = choose([7, 7], [7, 0], basin=3, status=(0, 0))
    assert result.candidate_index is None
    assert result.reason == "endorheic_lake_terminal"


def test_external_lake_does_not_switch_to_land_candidate():
    result = choose_topology_candidate(
        accumulation=np.array([100, 99]),
        source_basin=np.array([1, 1]),
        target_basin=np.array([1, 1]),
        source_lake=np.array([7, 0]),
        target_lake=np.array([7, 0]),
        crossed_active=np.array([False, True]),
        trace_status=np.array([0, 1]),
        primary_index=0,
        basins=BASINS,
    )
    assert result.reason == "unresolved_external_lake_no_outlet"


def test_cycle_audit_allows_self_terminal_but_finds_long_cycle():
    assert nonself_cycle_nodes(np.array([1, 2]), np.array([1, 1])) == []
    assert set(nonself_cycle_nodes(np.array([1, 2, 3]), np.array([2, 1, 3]))) == {
        1,
        2,
    }


def test_cycle_repair_uses_highest_scoring_legal_exit_and_is_deterministic():
    ids = np.array([10, 20, 30, 40])
    downstream = np.array([20, 10, 30, 40])
    targets = np.array(
        [[20, 30, -1], [10, 40, -1], [30, -1, -1], [40, -1, -1]]
    )
    scores = np.array([[100, 80, 0], [90, 85, 0], [1, 0, 0], [1, 0, 0]])
    result = repair_topology_cycles(ids, downstream, targets, scores)
    assert result.downstream.tolist() == [20, 40, 30, 40]
    assert result.repair_code.tolist() == [0, 1, 0, 0]
    assert result.selected_candidate.tolist() == [-1, 1, -1, -1]
    assert result.repaired_cycles == 1
    assert result.unresolved_cycles == 0
    assert directed_cycles(ids, result.downstream) == []


def test_cycle_repair_marks_only_one_node_when_no_legal_exit_exists():
    ids = np.array([10, 20, 30])
    downstream = np.array([20, 10, 30])
    targets = np.array([[20, -1], [10, -1], [30, -1]])
    scores = np.array([[100, 0], [90, 0], [1, 0]])
    result = repair_topology_cycles(ids, downstream, targets, scores)
    assert result.downstream.tolist() == [20, 20, 30]
    assert result.repair_code.tolist() == [0, 2, 0]
    assert result.repaired_cycles == 0
    assert result.unresolved_cycles == 1
    assert directed_cycles(ids, result.downstream) == []


def test_unresolved_cycle_breaks_weakest_native_path_not_smallest_id():
    ids = np.array([10, 20])
    downstream = np.array([20, 10])
    targets = np.array([[20], [10]])
    scores = np.array([[100], [20]])
    result = repair_topology_cycles(ids, downstream, targets, scores)
    assert result.downstream.tolist() == [20, 20]
    assert result.repair_code.tolist() == [0, 2]


def test_cycle_repair_rejects_exit_that_flows_back_into_cycle():
    ids = np.array([10, 20, 30, 40])
    downstream = np.array([20, 10, 10, 40])
    targets = np.array(
        [[20, 30, 40], [10, -1, -1], [10, -1, -1], [40, -1, -1]]
    )
    scores = np.array([[100, 95, 80], [90, 0, 0], [70, 0, 0], [1, 0, 0]])
    result = repair_topology_cycles(ids, downstream, targets, scores)
    assert result.downstream[0] == 40
    assert result.repair_code[0] == 1
    assert directed_cycles(ids, result.downstream) == []


def test_external_lake_reachability_requires_eventual_exit():
    ids = np.array([1, 2, 3, 4])
    lakes = np.array([7, 7, 8, 8])
    # Lake 7 exits to cell 3; lake 8 terminates internally, but is endorheic.
    mask = external_lake_unresolved_mask(
        ids,
        np.array([2, 3, 4, 4]),
        lakes,
        np.array([False, False, True, True]),
    )
    assert not mask.any()
    mask = external_lake_unresolved_mask(
        ids,
        np.array([2, 1, 4, 4]),
        lakes,
        np.array([False, False, True, True]),
    )
    assert mask.tolist() == [True, True, False, False]
