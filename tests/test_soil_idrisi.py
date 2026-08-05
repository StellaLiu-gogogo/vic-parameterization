from io import StringIO

import numpy as np

from vic_parameter.soil.idrisi import (
    parse_idrisi_doc,
    read_ascii_surface_window,
    target_crop_rows_north_to_south,
)


def test_parse_archived_grid_and_target_crop():
    grid = parse_idrisi_doc(
        "columns : 4320\nrows : 1686\nmin. X : -180\nmax. X : 180\n"
        "min. Y : -56.5\nmax. Y : 84\n"
    )
    assert grid.resolution_y == 1 / 12
    assert target_crop_rows_north_to_south(grid) == slice(0, 1680)


def test_read_surface_window_flips_to_increasing_latitude():
    source = StringIO("\n".join(str(value) for value in range(12)))
    actual = read_ascii_surface_window(
        source,
        source_shape=(3, 4),
        row_slice=slice(0, 2),
        column_slice=slice(1, 3),
    )
    np.testing.assert_allclose(actual, [[5, 6], [1, 2]])
