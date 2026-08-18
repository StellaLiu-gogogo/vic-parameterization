"""Generate and validate the locked VIC14 Root-A parameter fields."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import netCDF4
import numpy as np
import yaml


def load_root_contract(path: str | Path) -> dict[str, Any]:
    with Path(path).open(encoding="utf-8") as stream:
        contract = yaml.safe_load(stream)
    if contract.get("schema_version") != 1:
        raise ValueError("unsupported root contract schema_version")
    return contract


def contract_arrays(contract: dict[str, Any]) -> tuple[np.ndarray, np.ndarray]:
    classes = [int(v) for v in contract["classification"]["vic_axis"]]
    nz = int(contract["dimensions"]["root_zone"])
    depth_values = contract["values"]["root_depth_m"]
    default_depth = np.asarray(depth_values["default_vegetated"], dtype="f4")
    if default_depth.shape != (nz,):
        raise ValueError("default root depth does not match root_zone dimension")

    depths = np.repeat(default_depth[None, :], len(classes), axis=0)
    fractions = np.empty_like(depths)
    for index, veg_class in enumerate(classes):
        override = depth_values.get(veg_class, depth_values.get(str(veg_class)))
        if override is not None:
            depths[index] = np.asarray(override, dtype="f4")
        value = contract["values"]["root_fraction"].get(
            veg_class, contract["values"]["root_fraction"].get(str(veg_class))
        )
        if value is None:
            raise ValueError(f"missing root fraction for class {veg_class}")
        fractions[index] = np.asarray(value, dtype="f4")
    return depths, fractions


def validate_contract(contract: dict[str, Any]) -> None:
    depths, fractions = contract_arrays(contract)
    if np.any(depths < 0) or np.any(fractions < 0):
        raise ValueError("root depth and fraction must be non-negative")
    tol = float(contract["qa"]["fraction_sum_tolerance"])
    classes = np.asarray(contract["classification"]["vic_axis"], dtype=int)
    zero_classes = np.isclose(depths.sum(axis=1), 0)
    if not np.allclose(fractions[zero_classes].sum(axis=1), 0, atol=tol):
        raise ValueError("zero-depth classes must have zero root fraction")
    if not np.allclose(fractions[~zero_classes].sum(axis=1), 1, atol=tol):
        bad = classes[~zero_classes][
            ~np.isclose(fractions[~zero_classes].sum(axis=1), 1, atol=tol)
        ]
        raise ValueError(f"root fractions do not sum to one for classes {bad}")


def write_root_product(
    template_path: str | Path,
    output_path: str | Path,
    contract_path: str | Path,
    *,
    y_chunk: int = 168,
    compression_level: int = 4,
) -> None:
    """Write a root-only NetCDF on the template grid without changing template."""
    contract = load_root_contract(contract_path)
    validate_contract(contract)
    depths, fractions = contract_arrays(contract)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if output_path.exists():
        raise FileExistsError(f"refusing to overwrite existing output: {output_path}")

    with netCDF4.Dataset(template_path) as src, netCDF4.Dataset(
        output_path, "w", format="NETCDF4"
    ) as dst:
        for dim in ("lat", "lon"):
            dst.createDimension(dim, len(src.dimensions[dim]))
            src_var = src.variables[dim]
            dst_var = dst.createVariable(dim, src_var.dtype, (dim,))
            dst_var[:] = src_var[:]
            dst_var.setncatts({k: src_var.getncattr(k) for k in src_var.ncattrs() if k != "_FillValue"})

        classes = np.asarray(contract["classification"]["vic_axis"], dtype="i4")
        nz = int(contract["dimensions"]["root_zone"])
        dst.createDimension("veg_class", len(classes))
        dst.createDimension("root_zone", nz)
        dst.createVariable("veg_class", "i4", ("veg_class",))[:] = classes
        dst.createVariable("root_zone", "i4", ("root_zone",))[:] = np.arange(1, nz + 1)

        fill = np.float32(-9999.0)
        chunks = (1, nz, min(y_chunk, len(src.dimensions["lat"])), min(864, len(src.dimensions["lon"])))
        kwargs = dict(
            fill_value=fill,
            zlib=True,
            complevel=compression_level,
            shuffle=True,
            chunksizes=chunks,
        )
        root_depth = dst.createVariable(
            "root_depth", "f4", ("veg_class", "root_zone", "lat", "lon"), **kwargs
        )
        root_fract = dst.createVariable(
            "root_fract", "f4", ("veg_class", "root_zone", "lat", "lon"), **kwargs
        )
        root_depth.units = "m"
        root_depth.long_name = "root zone thickness"
        root_fract.units = "1"
        root_fract.long_name = "fraction of roots in root zone"
        dst.setncattr("product_id", contract["product_id"])
        dst.setncattr("root_contract", str(Path(contract_path).resolve()))
        dst.setncattr("source_template", str(Path(template_path).resolve()))

        mask_name = "run_cell" if "run_cell" in src.variables else "mask"
        mask_var = src.variables[mask_name]
        nlat = len(src.dimensions["lat"])
        for start in range(0, nlat, y_chunk):
            stop = min(start + y_chunk, nlat)
            active = np.ma.filled(mask_var[start:stop, :], 0).astype(bool)
            for veg_index in range(len(classes)):
                depth_block = np.broadcast_to(
                    depths[veg_index, :, None, None], (nz, stop - start, active.shape[1])
                ).copy()
                fraction_block = np.broadcast_to(
                    fractions[veg_index, :, None, None], (nz, stop - start, active.shape[1])
                ).copy()
                depth_block[:, ~active] = fill
                fraction_block[:, ~active] = fill
                root_depth[veg_index, :, start:stop, :] = depth_block
                root_fract[veg_index, :, start:stop, :] = fraction_block

