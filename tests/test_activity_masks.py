import numpy as np
import pytest

from vic_parameter.human_impact.activity_masks import (
    add_union_allocation_placeholders,
    pack_class_activity,
    unpack_class_activity,
)


def test_pack_and_unpack_class_activity():
    cv = np.zeros((16, 2, 2), dtype=np.float32)
    cv[0, 0, 0] = 1
    cv[11, 0, 1] = 0.5
    cv[15, 1, 1] = 1
    cv[3, 1, 0] = np.nan
    packed = pack_class_activity(cv)
    assert packed.tolist() == [[1, 1 << 11], [0, 1 << 15]]
    assert unpack_class_activity(packed, 11).tolist() == [[False, True], [False, False]]


def test_pack_requires_sixteen_classes():
    with pytest.raises(ValueError, match="16 vegetation classes"):
        pack_class_activity(np.zeros((14, 1, 1)))


def test_union_placeholders_preserve_closure_and_allocate_future_tiles():
    cv = np.zeros((16, 1, 2)); cv[0, 0, 0] = 0.7; cv[1, 0, 0] = 0.3; cv[15, 0, 1] = 1
    union = cv > 0; union[11, 0, 0] = True; union[13, 0, 0] = True
    result = add_union_allocation_placeholders(cv, union, epsilon=1e-6)
    assert result[11, 0, 0] == 1e-6 and result[13, 0, 0] == 1e-6
    assert result[0, 0, 0] == pytest.approx(0.7 - 2e-6)
    assert np.allclose(result.sum(axis=0), 1.0)
    assert np.array_equal(result > 0, union)
