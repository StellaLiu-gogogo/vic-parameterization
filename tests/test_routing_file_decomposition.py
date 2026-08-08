import numpy as np
import pytest

from tools.build_routing_file_decomposition import balanced_groups, terminal_indices


def test_terminal_indices_propagate_to_self_outlets():
    successor = np.array([1, 2, 2, 4, 4, 4])
    assert terminal_indices(successor).tolist() == [2, 2, 2, 4, 4, 4]


def test_terminal_indices_reject_non_self_cycle():
    with pytest.raises(ValueError, match="cycle"):
        terminal_indices(np.array([1, 0]))


def test_balanced_groups_keep_count_and_assign_all_basins():
    assignment, loads = balanced_groups(np.array([10, 7, 3, 2]), 2)
    assert sorted(assignment.tolist()) == [0, 0, 1, 1]
    assert loads.sum() == 22
    assert loads.max() - loads.min() <= 2
