import numpy as np
import pytest

from vic_parameter.cv_fallback import apply_barren_fallback, assert_active_closure


def test_barren_fallback_changes_only_missing_active_cells():
    cv = np.full((14, 2, 3), np.nan, dtype=np.float32)
    cv[:, 0, 0] = 0
    cv[1, 0, 0] = 0.25
    cv[9, 0, 0] = 0.75
    active = np.array([[True, True, False], [False, False, False]])
    fixed, flag = apply_barren_fallback(cv, active)
    assert np.array_equal(fixed[:, 0, 0], cv[:, 0, 0])
    assert flag[0, 1]
    assert fixed[13, 0, 1] == 1
    assert np.sum(fixed[:, 0, 1]) == 1
    assert np.isnan(fixed[:, 0, 2]).all()
    assert assert_active_closure(fixed, active) == 0


def test_closure_gate_rejects_active_nan():
    with pytest.raises(ValueError, match="non-finite"):
        assert_active_closure(np.full((14, 1, 1), np.nan), np.ones((1, 1), bool))
