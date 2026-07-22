import numpy as np

from vic_parameter.grid import VIC_GLOBAL_5MIN_NOGL


def test_canonical_grid_centres_and_extent():
    grid = VIC_GLOBAL_5MIN_NOGL
    grid.validate()
    assert grid.lon.size == 4320
    assert grid.lat.size == 1680
    assert np.isclose(grid.lon[0], -180 + 1 / 24)
    assert np.isclose(grid.lon[-1], 180 - 1 / 24)
    assert np.isclose(grid.lat[0], -56 + 1 / 24)
    assert np.isclose(grid.lat[-1], 84 - 1 / 24)


def test_bounds_are_contiguous():
    grid = VIC_GLOBAL_5MIN_NOGL
    assert np.allclose(grid.lon_bounds[:-1, 1], grid.lon_bounds[1:, 0])
    assert np.allclose(grid.lat_bounds[:-1, 1], grid.lat_bounds[1:, 0])
