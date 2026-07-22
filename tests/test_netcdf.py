import numpy as np
import pytest
import xarray as xr

from vic_parameter.netcdf import compressed_encoding, write_netcdf_atomic


def test_encoding_only_targets_data_variables():
    ds = xr.Dataset({"mask": (("lat", "lon"), np.ones((2, 3), dtype="int8"))})
    encoding = compressed_encoding(ds)
    assert set(encoding) == {"mask"}
    assert encoding["mask"]["zlib"] is True
    assert encoding["mask"]["complevel"] == 4


def test_atomic_writer_refuses_overwrite(tmp_path):
    ds = xr.Dataset({"value": ("x", np.arange(4, dtype="float32"))})
    output = tmp_path / "test.nc"
    write_netcdf_atomic(ds, output)
    with pytest.raises(FileExistsError):
        write_netcdf_atomic(ds, output)
