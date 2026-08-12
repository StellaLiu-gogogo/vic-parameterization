import numpy as np

from vic_parameter.modis.albedo_gapfill import (
    choose_dynamic_provenance,
    latitude_band_indices,
    support_weighted_mean,
)


def test_support_weighted_mean_ignores_invalid_values():
    mean, support = support_weighted_mean(
        np.array([0.1, 0.5, np.nan, 0.9]), np.array([1.0, 3.0, 8.0, 0.0])
    )
    assert np.isclose(mean, 0.4)
    assert support == 4.0


def test_latitude_bands_do_not_merge_hemispheres():
    bands = latitude_band_indices(np.array([-2.5, 2.5, 62.5, 67.5]), 5.0)
    assert bands.tolist() == [17, 18, 30, 31]


def test_dynamic_provenance_is_exclusive_and_strict_first():
    active = np.array([True, True, True, True, True, True, False])
    strict = np.array([0.2, np.nan, np.nan, np.nan, np.nan, np.nan, 0.2])
    usable = np.array([0.3, 0.3, np.nan, np.nan, np.nan, np.nan, 0.3])
    source = np.array([1, 1, 1, 2, 3, 4, 4], dtype="u1")
    assert choose_dynamic_provenance(active, strict, usable, source).tolist() == [1, 2, 3, 4, 5, 6, 0]
