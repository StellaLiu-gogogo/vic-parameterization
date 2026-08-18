from pathlib import Path
import subprocess
import sys

import netCDF4
import numpy as np


def test_build_year_landuse_forcing(tmp_path: Path):
    source = tmp_path / "cv.nc"
    output = tmp_path / "coverage_2003.nc"
    manifest = tmp_path / "manifest.json"
    with netCDF4.Dataset(source, "w") as dataset:
        dataset.createDimension("veg_class", 16)
        dataset.createDimension("lat", 2)
        dataset.createDimension("lon", 2)
        dataset.createVariable("veg_class", "i2", ("veg_class",))[:] = np.arange(1, 17)
        dataset.createVariable("lat", "f8", ("lat",))[:] = [0, 1]
        dataset.createVariable("lon", "f8", ("lon",))[:] = [2, 3]
        cv = dataset.createVariable("Cv", "f4", ("veg_class", "lat", "lon"), fill_value=np.nan)
        nveg = dataset.createVariable("Nveg", "i2", ("lat", "lon"), fill_value=-1)
        values = np.zeros((16, 2, 2), dtype="f4")
        values[0] = 0.75
        values[15] = 0.25
        cv[:] = values
        nveg[:] = [[1, 1], [1, -1]]
    subprocess.run(
        [
            sys.executable, "tools/build_version_a_landuse_forcing.py",
            "--year", "2003", "--source", str(source), "--output", str(output),
            "--manifest", str(manifest), "--y-chunk", "1",
        ],
        check=True,
    )
    with netCDF4.Dataset(output) as dataset:
        assert dataset["coverage"].dimensions == ("time", "veg_class", "lat", "lon")
        assert dataset["coverage"].shape == (1, 16, 2, 2)
        assert dataset["time"].units == "days since 2003-01-01 00:00:00"
        assert np.allclose(dataset["coverage"][:, :, :1, :].sum(axis=1), 1)
        assert dataset["coverage"][:, :, 1, 1].mask.all()
