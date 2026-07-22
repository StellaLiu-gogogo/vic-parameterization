"""Safe, compressed NetCDF writing helpers."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any
from uuid import uuid4

import xarray as xr


def compressed_encoding(
    dataset: xr.Dataset,
    *,
    compression_level: int = 4,
    shuffle: bool = True,
    fletcher32: bool = True,
) -> dict[str, dict[str, Any]]:
    """Return lossless HDF5 encoding for non-coordinate data variables."""
    if not 0 <= compression_level <= 9:
        raise ValueError("compression_level must be between 0 and 9")

    encoding: dict[str, dict[str, Any]] = {}
    for name, variable in dataset.data_vars.items():
        options: dict[str, Any] = {
            "zlib": True,
            "complevel": compression_level,
            "shuffle": shuffle,
            "fletcher32": fletcher32,
        }
        # Preserve explicitly selected storage types and fill values.
        for key in ("dtype", "_FillValue", "scale_factor", "add_offset"):
            if key in variable.encoding:
                options[key] = variable.encoding[key]
        encoding[name] = options
    return encoding


def write_netcdf_atomic(
    dataset: xr.Dataset,
    destination: str | Path,
    *,
    compression_level: int = 4,
) -> Path:
    """Write a compressed NetCDF without overwriting an existing product."""
    destination = Path(destination).resolve()
    if destination.exists():
        raise FileExistsError(f"Refusing to overwrite existing file: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)

    temporary = destination.with_name(f".{destination.name}.{uuid4().hex}.tmp.nc")
    try:
        dataset.to_netcdf(
            temporary,
            engine="netcdf4",
            format="NETCDF4",
            encoding=compressed_encoding(
                dataset, compression_level=compression_level
            ),
        )
        # A separate scientific validator will be added before publishing
        # production products. This basic check catches unreadable files now.
        with xr.open_dataset(temporary, engine="netcdf4") as check:
            check.load()
        os.replace(temporary, destination)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
    return destination
