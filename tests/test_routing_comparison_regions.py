import numpy as np

from tools.plot_routing_comparison_regions import classify_topology


def test_classify_same_turn_and_outlet_categories():
    # IDs follow row-major numbering on a 3x3 grid.
    ids = np.arange(1, 10, dtype=np.int64).reshape(3, 3)
    a = ids.copy()
    b = ids.copy()
    # Center: A east, B northeast -> 45-degree difference.
    a[1, 1] = ids[1, 2]
    b[1, 1] = ids[0, 2]
    # Top-left is an outlet only in A.
    a[0, 0] = ids[0, 0]
    b[0, 0] = ids[0, 1]
    direction, outlet = classify_topology(ids, a, ids, b)
    assert direction[1, 1] == 2
    assert outlet[0, 0] == 1


def test_classify_both_outlets():
    ids = np.array([[1]], dtype=np.int64)
    direction, outlet = classify_topology(ids, ids.copy(), ids, ids.copy())
    assert direction[0, 0] == 0
    assert outlet[0, 0] == 3
