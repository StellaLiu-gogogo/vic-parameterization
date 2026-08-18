"""Build the locked Version-A generic crop static component."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import netCDF4
import numpy as np
import yaml


SCALAR_FIELDS = {
    "overstory": ("i1", "1"),
    "rarc": ("f4", "s m-1"),
    "rmin": ("f4", "s m-1"),
    "wind_h": ("f4", "m"),
    "RGL": ("f4", "W m-2"),
    "rad_atten": ("f4", "1"),
    "wind_atten": ("f4", "1"),
    "trunk_ratio": ("f4", "1"),
}


def load_crop_static_contract(path: str | Path) -> dict[str, Any]:
    with Path(path).open(encoding="utf-8") as stream:
        contract = yaml.safe_load(stream)
    validate_crop_static_contract(contract)
    return contract


def validate_crop_static_contract(contract: dict[str, Any]) -> None:
    if contract.get("schema_version") != 1:
        raise ValueError("unsupported crop static contract schema_version")
    classes = [int(value) for value in contract["classes"]]
    if classes != [12, 14, 15]:
        raise ValueError("Version-A crop classes must be [12, 14, 15]")
    values = contract["values"]
    root_depth = np.asarray(values["root_depth_m"], dtype=float)
    root_fraction = np.asarray(values["root_fraction"], dtype=float)
    if root_depth.shape != (3,) or root_fraction.shape != (3,):
        raise ValueError("root arrays must contain three root zones")
    if np.any(root_depth < 0) or np.any(root_fraction < 0):
        raise ValueError("root values must be non-negative")
    tolerance = float(contract["qa"]["tolerance"])
    if not np.isclose(root_fraction.sum(), 1.0, atol=tolerance):
        raise ValueError("root fractions must sum to one")
    height = float(values["crop_height_m"])
    if not np.isclose(values["veg_rough_m"], 0.123 * height, atol=tolerance):
        raise ValueError("veg_rough must equal 0.123 * crop height")
    if not np.isclose(values["displacement_m"], 0.67 * height, atol=tolerance):
        raise ValueError("displacement must equal 0.67 * crop height")


def contract_values(contract: dict[str, Any]) -> dict[str, np.ndarray | float | int]:
    values = contract["values"]
    return {
        "overstory": int(values["overstory"]),
        "rarc": float(values["rarc_s_m-1"]),
        "rmin": float(values["rmin_s_m-1"]),
        "wind_h": float(values["wind_h_m"]),
        "RGL": float(values["RGL_W_m-2"]),
        "rad_atten": float(values["rad_atten"]),
        "wind_atten": float(values["wind_atten"]),
        "trunk_ratio": float(values["trunk_ratio"]),
        "veg_rough": float(values["veg_rough_m"]),
        "displacement": float(values["displacement_m"]),
        "root_depth": np.asarray(values["root_depth_m"], dtype="f4"),
        "root_fract": np.asarray(values["root_fraction"], dtype="f4"),
    }


def write_crop_static_component(
    a2_path: str | Path,
    output_path: str | Path,
    contract_path: str | Path,
    *,
    y_chunk: int = 120,
) -> None:
    """Write static fields over the union of active A2 crop canopy cells."""
    contract = load_crop_static_contract(contract_path)
    values = contract_values(contract)
    output_path = Path(output_path)
    if output_path.exists():
        raise FileExistsError(f"refusing to overwrite {output_path}")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = output_path.with_suffix(output_path.suffix + ".partial")
    if temporary.exists():
        raise FileExistsError(f"stale partial output exists: {temporary}")

    classes = np.asarray([int(value) for value in contract["classes"]], dtype="i2")
    try:
        with netCDF4.Dataset(a2_path) as source, netCDF4.Dataset(temporary, "w", format="NETCDF4") as target:
            if not np.array_equal(source["crop_tile"][:], classes):
                raise ValueError("A2 crop classes do not match static contract")
            nlat, nlon = len(source.dimensions["lat"]), len(source.dimensions["lon"])
            target.createDimension("month", 12)
            target.createDimension("crop_tile", 3)
            target.createDimension("root_zone", 3)
            target.createDimension("lat", nlat)
            target.createDimension("lon", nlon)
            for name in ("lat", "lon"):
                src = source[name]
                dst = target.createVariable(name, src.dtype, (name,))
                dst[:] = src[:]
                dst.setncatts({key: src.getncattr(key) for key in src.ncattrs() if key != "_FillValue"})
            target.createVariable("month", "i2", ("month",))[:] = np.arange(1, 13)
            crop = target.createVariable("crop_tile", "i2", ("crop_tile",))
            crop[:] = classes
            crop.class_names = "|".join(contract["classes"].values())
            target.createVariable("root_zone", "i2", ("root_zone",))[:] = np.arange(1, 4)

            common = dict(zlib=True, complevel=4, shuffle=True, fletcher32=True)
            scalar_vars = {}
            for name, (dtype, units) in SCALAR_FIELDS.items():
                scalar_vars[name] = target.createVariable(
                    name, dtype, ("crop_tile", "lat", "lon"), fill_value=-127 if dtype == "i1" else np.nan,
                    chunksizes=(1, min(y_chunk, nlat), min(480, nlon)), **common,
                )
                scalar_vars[name].units = units
            monthly_vars = {}
            for name, units in (("veg_rough", "m"), ("displacement", "m")):
                monthly_vars[name] = target.createVariable(
                    name, "f4", ("month", "crop_tile", "lat", "lon"), fill_value=np.nan,
                    chunksizes=(1, 1, min(y_chunk, nlat), min(480, nlon)), **common,
                )
                monthly_vars[name].units = units
            root_vars = {}
            for name, units in (("root_depth", "m"), ("root_fract", "1")):
                root_vars[name] = target.createVariable(
                    name, "f4", ("crop_tile", "root_zone", "lat", "lon"), fill_value=np.nan,
                    chunksizes=(1, 3, min(y_chunk, nlat), min(480, nlon)), **common,
                )
                root_vars[name].units = units

            for start in range(0, nlat, y_chunk):
                stop = min(start + y_chunk, nlat)
                active = np.zeros((stop - start, nlon), dtype=bool)
                for time in range(len(source.dimensions["time"])):
                    active |= np.isfinite(np.asarray(source["lai"][time, 0, start:stop, :]))
                for tile in range(3):
                    for name, variable in scalar_vars.items():
                        block = np.full(active.shape, variable._FillValue, dtype=variable.dtype)
                        block[active] = values[name]
                        variable[tile, start:stop, :] = block
                    for name, variable in monthly_vars.items():
                        block = np.full((12, *active.shape), np.nan, dtype="f4")
                        block[:, active] = values[name]
                        variable[:, tile, start:stop, :] = block
                    for name, variable in root_vars.items():
                        block = np.full((3, *active.shape), np.nan, dtype="f4")
                        for zone in range(3):
                            block[zone, active] = values[name][zone]
                        variable[tile, :, start:stop, :] = block
                target.sync()
            target.product_status = "A3 crop static component; not a complete VIC parameter bundle"
            target.scientific_contract = str(Path(contract_path).resolve())
            target.activity_mask = "union of finite A2 rainfed-crop LAI over 2003-2022"
            target.tile_identity_contract = "classes 12, 14 and 15 have identical vegetation static parameters"
        temporary.replace(output_path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def audit_crop_static_component(path: str | Path, contract_path: str | Path) -> dict[str, Any]:
    contract = load_crop_static_contract(contract_path)
    values = contract_values(contract)
    tolerance = float(contract["qa"]["tolerance"])
    failures: list[str] = []
    with netCDF4.Dataset(path) as dataset:
        active = np.isfinite(np.asarray(dataset["rarc"][0]))
        for name in SCALAR_FIELDS:
            data = np.asarray(dataset[name][:])
            if not np.allclose(data[:, active], values[name], atol=tolerance):
                failures.append(f"{name}_value_or_identity")
        for name in ("veg_rough", "displacement"):
            data = np.asarray(dataset[name][:])
            if not np.allclose(data[:, :, active], values[name], atol=tolerance):
                failures.append(f"{name}_value_or_identity")
        for name in ("root_depth", "root_fract"):
            data = np.asarray(dataset[name][:])
            expected = np.asarray(values[name])
            if not np.allclose(data[:, :, active], expected[None, :, None], atol=tolerance):
                failures.append(f"{name}_value_or_identity")
        fractions = np.asarray(dataset["root_fract"][:])
        closure = np.nansum(fractions, axis=1)
        if not np.allclose(closure[:, active], 1.0, atol=tolerance):
            failures.append("root_fraction_closure")
        return {
            "schema_version": 1,
            "status": "pass" if not failures else "fail",
            "failures": failures,
            "active_union_cells": int(active.sum()),
            "classes": [int(value) for value in dataset["crop_tile"][:]],
        }
