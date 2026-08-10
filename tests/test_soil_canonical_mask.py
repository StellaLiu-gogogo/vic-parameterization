import numpy as np
import xarray as xr

from vic_parameter.soil.canonical_mask import apply_canonical_mask, audit_canonical_mask


def test_apply_canonical_mask_clears_float_and_integer_spatial_values():
    coords = {"depth": range(3), "nlayer": range(3), "lat": [0.5], "lon": [0.5, 1.5]}
    data = {
        name: (("depth", "lat", "lon"), np.ones((3, 1, 2)))
        for name in ("Ksat", "porosity", "expt")
    }
    data["soil_depth"] = (("nlayer", "lat", "lon"), np.ones((3, 1, 2)))
    for name in ("Ds", "Dsmax", "Ws", "c"):
        data[name] = (("lat", "lon"), np.ones((1, 2)))
    data["soil_parameter_source_flag"] = (("depth", "lat", "lon"), np.ones((3, 1, 2), dtype=np.uint8))
    data["active_mask"] = (("lat", "lon"), np.ones((1, 2), dtype=np.uint8))
    tile = xr.Dataset(data, coords=coords)
    mask = xr.DataArray([[1, 0]], dims=("lat", "lon"), coords={"lat": [0.5], "lon": [0.5, 1.5]})
    output = apply_canonical_mask(tile, mask)
    assert np.isnan(output.Ksat[:, 0, 1]).all()
    assert np.all(output.soil_parameter_source_flag[:, 0, 1] == 0)
    assert audit_canonical_mask(output, mask)["ok"]
