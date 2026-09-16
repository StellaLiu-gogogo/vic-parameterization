import numpy as np

from vic_parameter.soil.effective_depth_experiment import combine_root_regolith_depth


def test_combination_tracks_each_limiter_and_fallback():
    result = combine_root_regolith_depth(
        material_depth_m=np.array([2.0, 1.0, 10.0, 2.0, 0.2, np.nan]),
        root_depth_m=np.array([1.0, 4.0, 7.0, np.nan, 0.1, 1.0]),
    )
    np.testing.assert_allclose(
        result.upper_profile_depth_m[:5], [1.0, 1.0, 3.0, 2.0, 0.6]
    )
    np.testing.assert_allclose(result.layer2_depth_m[:5], [0.7, 0.7, 2.7, 1.7, 0.3])
    np.testing.assert_equal(result.limiting_source, [1, 2, 3, 2, 4, 0])
    np.testing.assert_equal(result.root_depth_available, [1, 1, 1, 0, 1, 1])
    np.testing.assert_equal(result.shallow_material_overridden, [0, 0, 0, 0, 1, 0])


def test_invalid_vic_depth_contract_fails_closed():
    with np.testing.assert_raises(ValueError):
        combine_root_regolith_depth([1.0], [1.0], minimum_layer2_m=0.2)

