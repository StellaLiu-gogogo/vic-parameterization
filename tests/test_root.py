from pathlib import Path

import netCDF4
import numpy as np

from vic_parameter.root import contract_arrays, load_root_contract, validate_contract, write_root_product


CONTRACT = Path("configs/root_vic14_legacy5min_v1.yaml")


def test_locked_contract_values():
    contract = load_root_contract(CONTRACT)
    validate_contract(contract)
    depths, fractions = contract_arrays(contract)
    np.testing.assert_allclose(depths[0], [0.3, 0.7, 0.0])
    np.testing.assert_allclose(fractions[5], [0.6, 0.4, 0.0])
    np.testing.assert_allclose(fractions[9], [0.8, 0.2, 0.0])
    np.testing.assert_allclose(depths[13], 0)
    np.testing.assert_allclose(fractions[13], 0)


def test_writer_masks_inactive_cells(tmp_path):
    template = tmp_path / "template.nc"
    output = tmp_path / "root.nc"
    with netCDF4.Dataset(template, "w") as ds:
        ds.createDimension("lat", 2)
        ds.createDimension("lon", 3)
        ds.createVariable("lat", "f8", ("lat",))[:] = [-0.5, 0.5]
        ds.createVariable("lon", "f8", ("lon",))[:] = [0.5, 1.5, 2.5]
        ds.createVariable("run_cell", "i4", ("lat", "lon"), fill_value=0)[:] = [
            [1, 0, 1],
            [0, 1, 0],
        ]
    write_root_product(template, output, CONTRACT, y_chunk=1)
    with netCDF4.Dataset(output) as ds:
        assert ds["root_depth"].dimensions == ("veg_class", "root_zone", "lat", "lon")
        np.testing.assert_allclose(ds["root_depth"][0, :, 0, 0], [0.3, 0.7, 0.0])
        assert np.ma.is_masked(ds["root_depth"][0, 0, 0, 1])
        np.testing.assert_allclose(ds["root_fract"][13, :, 1, 1], [0, 0, 0])

