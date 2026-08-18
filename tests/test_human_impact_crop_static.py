from pathlib import Path

import netCDF4
import numpy as np
import yaml

from vic_parameter.human_impact.crop_static import (
    audit_crop_static_component,
    validate_crop_static_contract,
    write_crop_static_component,
)


def contract():
    return {
        "schema_version": 1,
        "product_id": "test",
        "classes": {12: "rainfed", 14: "nonpaddy", 15: "paddy"},
        "values": {
            "overstory": 0, "rarc_s_m-1": 25, "rmin_s_m-1": 220,
            "wind_h_m": 2, "RGL_W_m-2": 100, "rad_atten": 0.5,
            "wind_atten": 0.5, "trunk_ratio": 0.2, "crop_height_m": 1,
            "veg_rough_m": 0.123, "displacement_m": 0.67,
            "root_depth_m": [0.3, 0.7, 0], "root_fraction": [0.46, 0.54, 0],
        },
        "qa": {"tolerance": 1e-6},
    }


def test_contract_rejects_bad_root_closure():
    candidate = contract()
    candidate["values"]["root_fraction"] = [0.4, 0.4, 0]
    try:
        validate_crop_static_contract(candidate)
    except ValueError as error:
        assert "sum to one" in str(error)
    else:
        raise AssertionError("invalid root closure accepted")


def test_write_and_audit_crop_static_component(tmp_path: Path):
    a2 = tmp_path / "a2.nc"
    config = tmp_path / "contract.yaml"
    output = tmp_path / "a3.nc"
    config.write_text(yaml.safe_dump(contract()), encoding="utf-8")
    with netCDF4.Dataset(a2, "w") as dataset:
        for name, size in (("time", 2), ("crop_tile", 3), ("lat", 2), ("lon", 2)):
            dataset.createDimension(name, size)
        dataset.createVariable("time", "i2", ("time",))[:] = [0, 1]
        dataset.createVariable("crop_tile", "i2", ("crop_tile",))[:] = [12, 14, 15]
        dataset.createVariable("lat", "f8", ("lat",))[:] = [0, 1]
        dataset.createVariable("lon", "f8", ("lon",))[:] = [2, 3]
        lai = dataset.createVariable("lai", "f4", ("time", "crop_tile", "lat", "lon"), fill_value=np.nan)
        lai[:] = np.nan
        lai[0, :, 0, 0] = 1
        lai[1, :, 1, 1] = 2
    write_crop_static_component(a2, output, config, y_chunk=1)
    report = audit_crop_static_component(output, config)
    assert report["status"] == "pass"
    assert report["active_union_cells"] == 2
    with netCDF4.Dataset(output) as dataset:
        assert np.allclose(dataset["root_fract"][:, :, 0, 0], [[0.46, 0.54, 0]] * 3)
        assert dataset["rarc"][:, 0, 1].mask.all()
