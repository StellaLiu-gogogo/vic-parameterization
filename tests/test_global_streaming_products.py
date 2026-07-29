"""Small end-to-end tests for the streamed global vegetation builders."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import netCDF4
import numpy as np


ROOT = Path(__file__).resolve().parents[1]


def _write_annual(path: Path, year: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with netCDF4.Dataset(path, "w", format="NETCDF4") as root:
        root.createDimension("month", 12)
        root.createDimension("veg_class", 16)
        root.createDimension("lat", 2)
        root.createDimension("lon", 3)
        root.createVariable("month", "i2", ("month",))[:] = np.arange(1, 13)
        root.createVariable("veg_class", "i2", ("veg_class",))[:] = np.arange(1, 17)
        root.createVariable("lat", "f8", ("lat",))[:] = [0.25, -0.25]
        root.createVariable("lon", "f8", ("lon",))[:] = [0.25, 0.75, 1.25]
        shape = (12, 16, 2, 3)
        for tier in ("strict", "usable"):
            ndvi = root.createVariable(
                f"ndvi_{tier}", "f4", ("month", "veg_class", "lat", "lon"),
                fill_value=np.nan,
            )
            support = root.createVariable(
                f"weighted_subcell_days_{tier}", "f4",
                ("month", "veg_class", "lat", "lon"), fill_value=np.nan,
            )
            days = root.createVariable(
                f"valid_temporal_days_{tier}", "f4",
                ("month", "veg_class", "lat", "lon"), fill_value=np.nan,
            )
            ndvi[:] = np.full(shape, 0.2 + 0.01 * (year - 2003), dtype="f4")
            support[:] = np.full(shape, year - 2002, dtype="f4")
            days[:] = np.full(shape, 10, dtype="f4")
            if year == 2003:
                ndvi[0, 0, 0, 0] = np.nan
                support[0, 0, 0, 0] = np.nan
                days[0, 0, 0, 0] = np.nan


def test_streamed_timeseries_and_fcanopy(tmp_path: Path) -> None:
    annual = tmp_path / "annual"
    for year in range(2003, 2023):
        _write_annual(annual / f"MOD13A1_{year}.nc", year)

    dynamic = tmp_path / "ndvi_dynamic.nc"
    static = tmp_path / "ndvi_static.nc"
    report = tmp_path / "ndvi.json"
    subprocess.run(
        [
            sys.executable,
            str(ROOT / "tools/build_global_continuous_timeseries_streaming.py"),
            "--product", "MOD13A1",
            "--first-year-file", str(annual / "MOD13A1_2003.nc"),
            "--annual-pattern", str(annual / "{product}_{year}.nc"),
            "--dynamic-output", str(dynamic),
            "--static-output", str(static),
            "--report", str(report),
            "--lat-block", "1",
        ],
        check=True,
    )

    with netCDF4.Dataset(dynamic) as root:
        assert len(root.dimensions["time"]) == 240
        assert np.ma.is_masked(root["ndvi_strict"][0, 0, 0, 0])
        assert root["ndvi_strict"][12, 0, 0, 0] == np.float32(0.21)
    with netCDF4.Dataset(static) as root:
        weights = np.arange(2, 21, dtype="f8")
        values = 0.2 + 0.01 * np.arange(1, 20, dtype="f8")
        expected = np.average(values, weights=weights)
        assert np.isclose(root["ndvi_strict"][0, 0, 0, 0], expected)
        assert root["valid_year_count_strict"][0, 0, 0, 0] == 19
        assert root["valid_year_count_strict"][1, 0, 0, 0] == 20

    fc_dynamic = tmp_path / "fcanopy_dynamic.nc"
    fc_static = tmp_path / "fcanopy_static.nc"
    subprocess.run(
        [
            sys.executable,
            str(ROOT / "tools/build_global_fcanopy_streaming.py"),
            "--dynamic-ndvi", str(dynamic),
            "--static-ndvi", str(static),
            "--dynamic-output", str(fc_dynamic),
            "--static-output", str(fc_static),
            "--report", str(tmp_path / "fcanopy.json"),
            "--lat-block", "1",
        ],
        check=True,
    )
    with netCDF4.Dataset(fc_dynamic) as root:
        assert np.ma.is_masked(root["fcanopy_strict"][0, 0, 0, 0])
        assert np.isclose(root["fcanopy_strict"][12, 0, 0, 0], (0.21 - 0.1) / 0.7)
        assert np.all(root["fcanopy_strict"][:, 15, :, :] == 0)
