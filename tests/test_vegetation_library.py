from pathlib import Path

import netCDF4
import numpy as np

from vic_parameter.vegetation_library import contract_arrays, load_library_contract, write_vegetation_library


CONTRACT = Path("configs/vegetation_library_vic14_legacy5min_v1.yaml")


def test_height_derivations_and_bare_normalization():
    arrays = contract_arrays(load_library_contract(CONTRACT))
    np.testing.assert_allclose(arrays["displacement"], arrays["height"] * 0.67)
    np.testing.assert_allclose(arrays["veg_rough"], arrays["height"] * 0.123)
    assert arrays["rad_atten"][13] == 0
    assert arrays["wind_atten"][13] == 0
    assert arrays["overstory"][:5].tolist() == [1, 1, 1, 1, 1]


def test_writer_schema_and_mask(tmp_path):
    template = tmp_path / "template.nc"
    output = tmp_path / "library.nc"
    with netCDF4.Dataset(template, "w") as ds:
        ds.createDimension("lat", 2)
        ds.createDimension("lon", 2)
        ds.createVariable("lat", "f8", ("lat",))[:] = [-0.5, 0.5]
        ds.createVariable("lon", "f8", ("lon",))[:] = [0.5, 1.5]
        ds.createVariable("run_cell", "i4", ("lat", "lon"), fill_value=0)[:] = [[1, 0], [1, 1]]
    write_vegetation_library(template, output, CONTRACT, y_chunk=1)
    with netCDF4.Dataset(output) as ds:
        assert ds["rarc"].dimensions == ("veg_class", "lat", "lon")
        assert ds["veg_rough"].dimensions == ("veg_class", "month", "lat", "lon")
        np.testing.assert_allclose(ds["displacement"][0, :, 0, 0], 13.4)
        assert np.ma.is_masked(ds["rmin"][0, 0, 1])
        np.testing.assert_allclose(ds["rad_atten"][13, 1, 1], 0)

