import numpy as np

from vic_parameter.modis.global_mosaic import (
    accumulate_weighted,
    aligned_overlap,
    regular_cell_centers,
)


def test_regular_centers_and_clipped_aligned_overlap():
    target = regular_cell_centers(-1.0, 1.0, resolution=0.5)
    source = np.array([-1.25, -0.75, -0.25, 0.25])
    overlap = aligned_overlap(source, target)
    assert overlap is not None
    assert overlap.source == slice(1, 4)
    assert overlap.destination == slice(0, 3)


def test_aligned_overlap_rejects_shifted_grid():
    target = regular_cell_centers(-1.0, 1.0, resolution=0.5)
    with np.testing.assert_raises(ValueError):
        aligned_overlap(np.array([-0.70, -0.20]), target)


def test_support_weighted_accumulation_and_temporal_maximum():
    shape = (1, 1, 2)
    numerator = np.zeros(shape, dtype="float64")
    support = np.zeros(shape, dtype="float64")
    temporal = np.zeros(shape, dtype="float32")
    count = np.zeros(shape, dtype="uint16")
    accumulate_weighted(
        numerator,
        support,
        temporal,
        count,
        np.array([[[2.0, np.nan]]]),
        np.array([[[1.0, 4.0]]]),
        np.array([[[8.0, 8.0]]]),
    )
    accumulate_weighted(
        numerator,
        support,
        temporal,
        count,
        np.array([[[8.0, 5.0]]]),
        np.array([[[3.0, 2.0]]]),
        np.array([[[16.0, 12.0]]]),
    )
    mean = np.divide(
        numerator,
        support,
        out=np.full(shape, np.nan),
        where=support > 0,
    )
    np.testing.assert_allclose(mean, [[[6.5, 5.0]]])
    np.testing.assert_allclose(support, [[[4.0, 2.0]]])
    np.testing.assert_allclose(temporal, [[[16.0, 12.0]]])
    np.testing.assert_array_equal(count, [[[2, 1]]])
