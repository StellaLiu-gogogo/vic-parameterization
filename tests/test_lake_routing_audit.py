import numpy as np

from vic_parameter.lake_routing_audit import (
    PAIR_DTYPE,
    audit_lake_pairs,
    unique_pairs,
)


def test_unique_pairs_drops_zero_and_duplicates():
    pairs = unique_pairs(
        np.array([0, 7, 7, 7, 8]), np.array([1, 2, 2, 3, 4])
    )
    assert pairs.tolist() == [(7, 2), (7, 3), (8, 4)]


def test_classifies_self_internal_external_and_missing():
    pairs = np.array([(7, 0), (7, 1), (8, 2), (9, 3)], dtype=PAIR_DTYPE)
    active = np.ones(5, dtype=bool)
    ids = np.array([10, 11, 12, 13, 14])
    downstream = np.array([10, 11, 14, 99, 14])
    result, summary = audit_lake_pairs(pairs, active, ids, downstream)
    # Lake 7 cells 0/1 are self-links; lake 8 exits from cell 2 to cell 4;
    # lake 9 points to an ID absent from the active routing set.
    assert result["self_link"].tolist() == [True, True, False, False]
    assert result["external_outlet"].tolist() == [False, False, True, False]
    assert result["missing_downstream"].tolist() == [False, False, False, True]
    assert summary["self_link_pairs"] == 2
    assert summary["external_outlet_pairs"] == 1
