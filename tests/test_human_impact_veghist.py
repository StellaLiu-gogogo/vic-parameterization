import numpy as np
import pytest

from vic_parameter.human_impact.veghist import class_source, merge_active_values


def test_16_class_source_mapping():
    assert class_source(0) == ("natural", 0)
    assert class_source(10) == ("natural", 10)
    assert class_source(11) == ("crop", 0)
    assert class_source(12) == ("natural", 12)
    assert class_source(13) == ("crop", 1)
    assert class_source(14) == ("crop", 2)
    assert class_source(15) == ("natural", 13)
    with pytest.raises(ValueError, match="0..15"):
        class_source(16)


def test_merge_uses_static_only_for_active_dynamic_gaps_and_then_override():
    dynamic = np.array([1.0, np.nan, 3.0, np.nan])
    static = np.array([10.0, 20.0, 30.0, 40.0])
    active = np.array([True, True, False, False])
    override = np.array([np.nan, 2.0, 4.0, np.nan])
    result, counts = merge_active_values(dynamic, static, active, override)
    np.testing.assert_allclose(result[:2], [1.0, 2.0])
    assert np.isnan(result[2:]).all()
    assert counts == {"direct_dynamic": 1, "static_fallback": 0, "b3_override": 1, "inactive": 2}


def test_merge_rejects_unresolved_active_value():
    with pytest.raises(ValueError, match="remain unresolved"):
        merge_active_values([np.nan], [np.nan], [True])
