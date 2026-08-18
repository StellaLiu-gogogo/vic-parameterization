"""Zeng (2001) cumulative root distribution and soil-layer discretization."""

from __future__ import annotations

from pathlib import Path

import netCDF4
import numpy as np
import yaml


def cumulative_root_fraction(depth_m, a_m1: float, b_m1: float):
    depth = np.asarray(depth_m, dtype=float)
    if np.any(depth < 0) or a_m1 <= 0 or b_m1 <= 0:
        raise ValueError("depth must be non-negative and coefficients positive")
    return 1.0 - 0.5 * (np.exp(-a_m1 * depth) + np.exp(-b_m1 * depth))


def fractions_for_soil_layers(layer_depth_m, a_m1: float, b_m1: float):
    """Integrate the Zeng curve over local soil layers and renormalize in-profile roots.

    This intentionally discards the fraction below the modeled soil bottom instead
    of allowing VIC to collapse it into the deepest layer.
    """
    layer_depth = np.asarray(layer_depth_m, dtype=float)
    if layer_depth.ndim < 1 or layer_depth.shape[0] == 0:
        raise ValueError("layer_depth_m must have a non-empty leading layer axis")
    if np.any(~np.isfinite(layer_depth)) or np.any(layer_depth <= 0):
        raise ValueError("all soil-layer thicknesses must be finite and positive")
    interfaces = np.concatenate(
        [np.zeros_like(layer_depth[:1]), np.cumsum(layer_depth, axis=0)], axis=0
    )
    cumulative = cumulative_root_fraction(interfaces, a_m1, b_m1)
    fractions = np.diff(cumulative, axis=0)
    accessible = fractions.sum(axis=0, keepdims=True)
    if np.any(accessible <= 1.0e-12):
        raise ValueError("accessible root fraction is zero")
    return fractions / accessible


def load_zeng_contract(path: str | Path) -> dict:
    with Path(path).open(encoding="utf-8") as stream:
        contract = yaml.safe_load(stream)
    if contract.get("schema_version") != 1:
        raise ValueError("unsupported Root-B contract schema_version")
    return contract


def write_zeng_root_product(
    soil_path: str | Path,
    output_path: str | Path,
    contract_path: str | Path,
    *,
    y_chunk: int = 84,
    compression_level: int = 4,
) -> None:
    """Build soil-dependent Root-B fields without modifying the soil product."""
    contract = load_zeng_contract(contract_path)
    output_path = Path(output_path)
    if output_path.exists():
        raise FileExistsError(f"refusing to overwrite existing output: {output_path}")
    partial = output_path.with_suffix(output_path.suffix + ".partial")
    if partial.exists():
        raise FileExistsError(f"stale partial output exists: {partial}")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    coefficients = contract["coefficients"]
    classes = np.arange(1, 15, dtype="i4")
    fill = np.float32(-9999.0)
    try:
        with netCDF4.Dataset(soil_path) as soil, netCDF4.Dataset(
            partial, "w", format="NETCDF4"
        ) as target:
            if soil["depth"].dimensions != ("nlayer", "lat", "lon"):
                raise ValueError("soil depth must have dimensions (nlayer, lat, lon)")
            if soil["depth"].shape[0] != 3:
                raise ValueError("Root-B v1 requires exactly three VIC soil layers")
            for dimension in ("lat", "lon"):
                target.createDimension(dimension, len(soil.dimensions[dimension]))
                source = soil[dimension]
                variable = target.createVariable(dimension, source.dtype, (dimension,))
                variable[:] = source[:]
                variable.setncatts(
                    {name: source.getncattr(name) for name in source.ncattrs() if name != "_FillValue"}
                )
            target.createDimension("veg_class", 14)
            target.createDimension("root_zone", 3)
            target.createVariable("veg_class", "i4", ("veg_class",))[:] = classes
            target.createVariable("root_zone", "i4", ("root_zone",))[:] = [1, 2, 3]

            lon_chunk = min(864, len(soil.dimensions["lon"]))
            chunks = (1, 3, min(y_chunk, len(soil.dimensions["lat"])), lon_chunk)
            options = dict(
                fill_value=fill,
                zlib=True,
                complevel=compression_level,
                shuffle=True,
                chunksizes=chunks,
            )
            root_depth = target.createVariable(
                "root_depth", "f4", ("veg_class", "root_zone", "lat", "lon"), **options
            )
            root_fract = target.createVariable(
                "root_fract", "f4", ("veg_class", "root_zone", "lat", "lon"), **options
            )
            diagnostic_options = dict(options)
            diagnostic_options["chunksizes"] = (
                1,
                min(y_chunk, len(soil.dimensions["lat"])),
                lon_chunk,
            )
            accessible = target.createVariable(
                "root_fraction_accessible_in_soil",
                "f4",
                ("veg_class", "lat", "lon"),
                **diagnostic_options,
            )
            truncated = target.createVariable(
                "root_fraction_below_soil",
                "f4",
                ("veg_class", "lat", "lon"),
                **diagnostic_options,
            )
            root_depth.units = "m"
            root_fract.units = accessible.units = truncated.units = "1"
            target.product_id = contract["product_id"]
            target.root_contract = str(Path(contract_path).resolve())
            target.source_soil_product = str(Path(soil_path).resolve())
            target.root_profile_normalization = contract["equation"]["normalization"]

            mask_name = "run_cell" if "run_cell" in soil.variables else "mask"
            nlat = len(soil.dimensions["lat"])
            for start in range(0, nlat, y_chunk):
                stop = min(start + y_chunk, nlat)
                active = np.ma.filled(soil[mask_name][start:stop, :], 0).astype(bool)
                depth = np.ma.filled(soil["depth"][:, start:stop, :], np.nan).astype("f8")
                valid = active & np.all(np.isfinite(depth) & (depth > 0), axis=0)
                for index, veg_class in enumerate(classes):
                    record = coefficients.get(int(veg_class), coefficients.get(str(int(veg_class))))
                    if record is None:
                        raise ValueError(f"missing coefficient record for class {veg_class}")
                    depth_out = np.broadcast_to(depth, depth.shape).astype("f4", copy=True)
                    fract_out = np.zeros(depth.shape, dtype="f4")
                    accessible_out = np.zeros(active.shape, dtype="f4")
                    truncated_out = np.zeros(active.shape, dtype="f4")
                    if not record.get("excluded", False):
                        a = float(record["a_m-1"])
                        b = float(record["b_m-1"])
                        local_depth = depth[:, valid]
                        raw_accessible = cumulative_root_fraction(local_depth.sum(axis=0), a, b)
                        fract_out[:, valid] = fractions_for_soil_layers(local_depth, a, b).astype("f4")
                        accessible_out[valid] = raw_accessible.astype("f4")
                        truncated_out[valid] = (1.0 - raw_accessible).astype("f4")
                    else:
                        depth_out[:, valid] = 0.0
                    depth_out[:, ~valid] = fill
                    fract_out[:, ~valid] = fill
                    accessible_out[~valid] = fill
                    truncated_out[~valid] = fill
                    root_depth[index, :, start:stop, :] = depth_out
                    root_fract[index, :, start:stop, :] = fract_out
                    accessible[index, start:stop, :] = accessible_out
                    truncated[index, start:stop, :] = truncated_out
    except Exception:
        partial.unlink(missing_ok=True)
        raise
    partial.replace(output_path)
