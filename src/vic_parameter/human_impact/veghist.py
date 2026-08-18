"""Build monthly vegetation-history forcing for the 16-class product."""

from __future__ import annotations

import calendar
import os
from pathlib import Path

import netCDF4
import numpy as np


VARIABLES = ("lai", "fcanopy", "albedo")
# Each entry is (source family, zero-based source class).
CLASS_SOURCES = (
    *(("natural", index) for index in range(11)),
    ("crop", 0),
    ("natural", 12),
    ("crop", 1),
    ("crop", 2),
    ("natural", 13),
)


def class_source(class_index: int) -> tuple[str, int]:
    """Return the source family and class index for a human-impact class."""
    if not 0 <= class_index < len(CLASS_SOURCES):
        raise ValueError("class_index must be in 0..15")
    return CLASS_SOURCES[class_index]


def merge_active_values(
    dynamic: np.ndarray,
    static: np.ndarray,
    active: np.ndarray,
    override: np.ndarray | None = None,
) -> tuple[np.ndarray, dict[str, int]]:
    """Fill active dynamic gaps from static values and apply an optional override."""
    dynamic = np.asarray(dynamic, dtype=np.float32)
    static = np.asarray(static, dtype=np.float32)
    active = np.asarray(active, dtype=bool)
    if dynamic.shape != static.shape or dynamic.shape != active.shape:
        raise ValueError("dynamic, static, and active shapes must match")
    result = np.full(dynamic.shape, np.nan, dtype=np.float32)
    direct = active & np.isfinite(dynamic)
    fallback = active & ~np.isfinite(dynamic) & np.isfinite(static)
    result[direct] = dynamic[direct]
    result[fallback] = static[fallback]
    overridden = np.zeros(active.shape, dtype=bool)
    if override is not None:
        override = np.asarray(override, dtype=np.float32)
        if override.shape != active.shape:
            raise ValueError("override shape must match")
        overridden = active & np.isfinite(override)
        result[overridden] = override[overridden]
    unresolved = active & ~np.isfinite(result)
    if np.any(unresolved):
        raise ValueError(f"{int(unresolved.sum())} active values remain unresolved")
    return result, {
        "direct_dynamic": int((direct & ~overridden).sum()),
        "static_fallback": int((fallback & ~overridden).sum()),
        "b3_override": int(overridden.sum()),
        "inactive": int((~active).sum()),
    }


def _copy_coordinate(source, target, name: str, dtype: str) -> None:
    src = source[name]
    dst = target.createVariable(name, dtype, (name,))
    dst[:] = src[:]
    for attr in src.ncattrs():
        if attr != "_FillValue":
            setattr(dst, attr, getattr(src, attr))


def write_monthly_veghist_year(
    *,
    year: int,
    natural_paths: dict[str, str | Path],
    crop_path: str | Path,
    static_path: str | Path,
    b3_path: str | Path,
    output: str | Path,
    row_block: int = 16,
    observed_start: int = 2003,
    observed_end: int = 2022,
) -> dict[str, dict[str, int]]:
    """Write one 12-record forcing file and return provenance counts."""
    if not observed_start <= year <= observed_end:
        raise ValueError(f"year must be in {observed_start}..{observed_end}")
    if set(natural_paths) != set(VARIABLES):
        raise ValueError(f"natural_paths must contain exactly {VARIABLES}")
    if row_block < 1:
        raise ValueError("row_block must be positive")

    output = Path(output)
    partial = output.with_suffix(output.suffix + ".partial")
    if output.exists() or partial.exists():
        raise FileExistsError(f"refusing to overwrite {output} or {partial}")
    output.parent.mkdir(parents=True, exist_ok=True)
    natural = {name: netCDF4.Dataset(path) for name, path in natural_paths.items()}
    crop = netCDF4.Dataset(crop_path)
    static = netCDF4.Dataset(static_path)
    b3 = netCDF4.Dataset(b3_path)
    counts = {name: {key: 0 for key in ("direct_dynamic", "static_fallback", "b3_override", "inactive")} for name in VARIABLES}
    try:
        reference = natural["lai"]
        nlat, nlon = len(reference.dimensions["lat"]), len(reference.dimensions["lon"])
        if len(static.dimensions["veg_class"]) != 16:
            raise ValueError("static component must contain 16 vegetation classes")
        time_start = (year - observed_start) * 12
        with netCDF4.Dataset(partial, "w", format="NETCDF4") as dst:
            for name, size in (("time", 12), ("veg_class", 16), ("lat", nlat), ("lon", nlon)):
                dst.createDimension(name, size)
            time = dst.createVariable("time", "f8", ("time",))
            starts = np.cumsum([0] + [calendar.monthrange(year, month)[1] for month in range(1, 12)])
            time[:] = starts
            time.units = f"days since {year:04d}-01-01 00:00:00"
            time.calendar = "standard"
            time.long_name = "time"
            veg = dst.createVariable("veg_class", "i2", ("veg_class",))
            veg[:] = np.arange(1, 17, dtype=np.int16)
            if hasattr(static["veg_class"], "class_names"):
                veg.class_names = static["veg_class"].class_names
            _copy_coordinate(reference, dst, "lat", "f8")
            _copy_coordinate(reference, dst, "lon", "f8")
            outputs = {}
            for name in VARIABLES:
                outputs[name] = dst.createVariable(
                    name, "f4", ("time", "veg_class", "lat", "lon"),
                    fill_value=np.float32(np.nan), zlib=True, complevel=4, shuffle=True,
                    chunksizes=(1, 1, min(row_block, nlat), nlon),
                )
            for month in range(12):
                source_time = time_start + month
                for human_class in range(16):
                    family, source_class = class_source(human_class)
                    for row_start in range(0, nlat, row_block):
                        rows = slice(row_start, min(row_start + row_block, nlat))
                        active = np.asarray(static["Cv"][human_class, rows, :]) > 0
                        for name in VARIABLES:
                            if family == "natural":
                                dynamic = natural[name][name][source_time, source_class, rows, :]
                            else:
                                dynamic = crop[name][source_time, source_class, rows, :]
                            static_name = "LAI" if name == "lai" else name
                            climatology = static[static_name][human_class, month, rows, :]
                            override = b3[static_name][source_time, rows, :] if human_class == 15 else None
                            values, block_counts = merge_active_values(
                                np.ma.filled(dynamic, np.nan),
                                np.ma.filled(climatology, np.nan), active,
                                None if override is None else np.ma.filled(override, np.nan),
                            )
                            outputs[name][month, human_class, rows, :] = values
                            for key, value in block_counts.items():
                                counts[name][key] += value
            dst.title = "Monthly VIC vegetation-history forcing for HumanImpact Version A 16-class product"
            dst.year = year
            dst.class_mapping = "natural 1-11; crop 12; urban 13; crop 14-15; natural bare 14 mapped to human 16"
            dst.active_tile_rule = "write finite values wherever static parameter Cv > 0"
            dst.gap_rule = "natural/crop dynamic first; same-class static v4 climatology fallback"
            dst.numerical_barren_rule = "class 16 uses finite B3 values before all other values"
            dst.product_status = "candidate pending yearly QA and VIC smoke test"
        os.replace(partial, output)
        return counts
    finally:
        for root in [*natural.values(), crop, static, b3]:
            root.close()
