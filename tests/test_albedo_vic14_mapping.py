import numpy as np

from vic_parameter.landcover import remap_lctype2_to_vic14


def test_albedo_raw_lctype2_slots_follow_locked_dropper_vic14_mapping():
    raw = np.arange(16, dtype="float32")[:, None]

    mapped = remap_lctype2_to_vic14(raw)

    assert mapped.shape == (14, 1)
    assert mapped[:, 0].tolist() == [
        1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12 + 14, 13, 15
    ]
    assert 0 not in mapped[:, 0]
