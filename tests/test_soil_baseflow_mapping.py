import numpy as np
import xarray as xr

from vic_parameter.soil.baseflow import (
    BaseflowOption,
    attach_nijssen_baseflow_nearest,
    validate_baseflow_semantics,
)


def test_attach_nijssen_baseflow_uses_overloaded_file_names_with_metadata():
    tile = xr.Dataset(coords={"lat": [0.1], "lon": [0.1, 1.1]})
    rows = np.array(
        [(0.25, 0.25, 0.01, 0.02, 50.0, 2.0), (0.25, 1.25, 0.03, 0.04, 60.0, 3.0)],
        dtype=[("lat", "f8"), ("lon", "f8"), ("d1", "f8"), ("d2", "f8"), ("d3", "f8"), ("d4", "f8")],
    )
    output = attach_nijssen_baseflow_nearest(tile, rows)
    np.testing.assert_allclose(output.Ds, [[0.01, 0.03]])
    np.testing.assert_allclose(output.Ws, [[50.0, 60.0]])
    assert output.attrs["baseflow_runtime_used_when_GWM_true"] == "false"
    assert validate_baseflow_semantics(output, BaseflowOption.NIJSSEN2001).ok
