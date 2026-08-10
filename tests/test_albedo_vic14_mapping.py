import numpy as np

from vic_parameter.landcover import remap_lctype2_to_vic14
from vic_parameter.modis.albedo_vic14 import apply_activity_mask, remap_weighted_field


def test_albedo_raw_lctype2_slots_follow_locked_dropper_vic14_mapping():
    raw = np.arange(16, dtype="float32")[:, None]

    mapped = remap_lctype2_to_vic14(raw)

    assert mapped.shape == (14, 1)
    assert mapped[:, 0].tolist() == [
        1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12 + 14, 13, 15
    ]
    assert 0 not in mapped[:, 0]


def test_albedo_crop_slots_are_support_weighted_not_arithmetic_mean():
    field = np.full((16, 1), np.nan, dtype="float32")
    support = np.zeros((16, 1), dtype="float32")
    field[12, 0], support[12, 0] = 0.1, 1
    field[14, 0], support[14, 0] = 0.5, 3

    mapped, mapped_support = remap_weighted_field(field, support)

    assert np.isclose(mapped[11, 0], 0.4)
    assert mapped_support[11, 0] == 4
    assert np.isnan(mapped[0, 0])


def test_albedo_activity_mask_uses_annual_vic14_cv():
    values = np.ones((2, 14, 1, 2), dtype="float32")
    cv = np.ones((14, 1, 2), dtype="float32")
    cv[3, 0, 0] = 0
    cv[:, 0, 1] = np.nan

    masked = apply_activity_mask(values, cv)

    assert np.isnan(masked[:, 3, 0, 0]).all()
    assert np.isnan(masked[:, :, 0, 1]).all()
    assert np.isfinite(masked[:, 2, 0, 0]).all()
