"""Build the locked VIC14 static vegetation-library candidate."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import netCDF4
import numpy as np
import yaml


STATIC_FIELDS = {
    "overstory": ("i1", "1"),
    "rarc": ("f4", "s m-1"),
    "rmin": ("f4", "s m-1"),
    "RGL": ("f4", "W m-2"),
    "rad_atten": ("f4", "1"),
    "wind_atten": ("f4", "1"),
    "trunk_ratio": ("f4", "1"),
    "wind_h": ("f4", "m"),
}

CONTRACT_KEYS = {
    "overstory": "overstory",
    "rarc": "rarc_s_m",
    "rmin": "rmin_s_m",
    "RGL": "RGL_W_m2",
    "rad_atten": "rad_atten",
    "wind_atten": "wind_atten",
    "trunk_ratio": "trunk_ratio",
    "wind_h": "wind_h_m",
}


def load_library_contract(path: str | Path) -> dict[str, Any]:
    with Path(path).open(encoding="utf-8") as stream:
        contract = yaml.safe_load(stream)
    if contract.get("schema_version") != 1:
        raise ValueError("unsupported vegetation-library contract")
    return contract


def contract_arrays(contract: dict[str, Any]) -> dict[str, np.ndarray]:
    classes = contract["classification"]["vic_axis"]
    nveg = len(classes)
    arrays = {}
    for output_name, key in CONTRACT_KEYS.items():
        values = np.asarray(contract["class_constants"][key])
        if values.shape != (nveg,):
            raise ValueError(f"{key} must have one value per vegetation class")
        arrays[output_name] = values
    height = np.asarray(contract["class_height_m"], dtype=float)
    if height.shape != (nveg,) or np.any(height < 0):
        raise ValueError("class_height_m must be non-negative with one value per class")
    arrays["height"] = height
    arrays["displacement"] = height * float(contract["height_derivation"]["displacement_factor"])
    arrays["veg_rough"] = height * float(contract["height_derivation"]["roughness_factor"])
    return arrays


def write_vegetation_library(
    template_path: str | Path,
    output_path: str | Path,
    contract_path: str | Path,
    *,
    y_chunk: int = 168,
    compression_level: int = 4,
) -> None:
    contract = load_library_contract(contract_path)
    arrays = contract_arrays(contract)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if output_path.exists():
        raise FileExistsError(f"refusing to overwrite existing output: {output_path}")

    with netCDF4.Dataset(template_path) as src, netCDF4.Dataset(output_path, "w", format="NETCDF4") as dst:
        for dim in ("lat", "lon"):
            dst.createDimension(dim, len(src.dimensions[dim]))
            source = src[dim]
            target = dst.createVariable(dim, source.dtype, (dim,))
            target[:] = source[:]
            target.setncatts({key: source.getncattr(key) for key in source.ncattrs() if key != "_FillValue"})
        classes = np.asarray(contract["classification"]["vic_axis"], dtype="i4")
        dst.createDimension("veg_class", len(classes))
        dst.createDimension("month", 12)
        dst.createVariable("veg_class", "i4", ("veg_class",))[:] = classes
        dst.createVariable("month", "i4", ("month",))[:] = np.arange(1, 13)
        dst.setncattr("product_id", contract["product_id"])
        dst.setncattr("library_contract", str(Path(contract_path).resolve()))
        dst.setncattr("source_template", str(Path(template_path).resolve()))

        nlat = len(src.dimensions["lat"])
        nlon = len(src.dimensions["lon"])
        float_fill = np.float32(-9999.0)
        variables = {}
        for name, (dtype, units) in STATIC_FIELDS.items():
            fill = np.int8(-127) if dtype == "i1" else float_fill
            variables[name] = dst.createVariable(
                name,
                dtype,
                ("veg_class", "lat", "lon"),
                fill_value=fill,
                zlib=True,
                complevel=compression_level,
                shuffle=True,
                chunksizes=(1, min(y_chunk, nlat), min(864, nlon)),
            )
            variables[name].units = units
        for name, units in (("displacement", "m"), ("veg_rough", "m")):
            variables[name] = dst.createVariable(
                name,
                "f4",
                ("veg_class", "month", "lat", "lon"),
                fill_value=float_fill,
                zlib=True,
                complevel=compression_level,
                shuffle=True,
                chunksizes=(1, 1, min(y_chunk, nlat), min(864, nlon)),
            )
            variables[name].units = units

        mask_name = "run_cell" if "run_cell" in src.variables else "mask"
        for start in range(0, nlat, y_chunk):
            stop = min(start + y_chunk, nlat)
            active = np.ma.filled(src[mask_name][start:stop], 0).astype(bool)
            for veg_index in range(len(classes)):
                for name in STATIC_FIELDS:
                    value = arrays[name][veg_index]
                    block = np.full(active.shape, value, dtype=variables[name].dtype)
                    block[~active] = variables[name]._FillValue
                    variables[name][veg_index, start:stop] = block
                for name in ("displacement", "veg_rough"):
                    block = np.full((12, *active.shape), arrays[name][veg_index], dtype="f4")
                    block[:, ~active] = float_fill
                    variables[name][veg_index, :, start:stop] = block

