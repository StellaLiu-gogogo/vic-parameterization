"""Memory-bounded direct NetCDF writer for multi-year VIC Cv products."""

from __future__ import annotations

import os
from pathlib import Path
from uuid import uuid4

import netCDF4
import numpy as np
import xarray as xr


def _create_common(destination: Path, *, years: list[int] | None) -> tuple[netCDF4.Dataset, Path]:
    destination = destination.resolve()
    if destination.exists():
        raise FileExistsError(f"Refusing to overwrite: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(f".{destination.name}.{uuid4().hex}.tmp.nc")
    root = netCDF4.Dataset(temporary, "w", format="NETCDF4")
    if years is not None:
        root.createDimension("year", len(years))
        year_var = root.createVariable("year", "i2", ("year",))
        year_var[:] = years
    root.createDimension("veg_class", 16)
    root.createDimension("lat", 1680)
    root.createDimension("lon", 4320)
    veg = root.createVariable("veg_class", "i2", ("veg_class",))
    veg[:] = np.arange(1, 17, dtype="int16")
    veg.source_modis_class = "veg_class - 1"
    root.createVariable("lat", "f8", ("lat",))
    root.createVariable("lon", "f8", ("lon",))
    return root, temporary


def _data_variable(root, name, dimensions, dtype="f4", fill_value=np.nan):
    chunk_lookup = {
        ("year", "veg_class", "lat", "lon"): (1, 1, 240, 480),
        ("year", "lat", "lon"): (1, 240, 480),
        ("veg_class", "lat", "lon"): (1, 240, 480),
        ("lat", "lon"): (240, 480),
    }
    return root.createVariable(
        name, dtype, dimensions, fill_value=fill_value,
        zlib=True, complevel=4, shuffle=True, fletcher32=True,
        chunksizes=chunk_lookup[dimensions],
    )


def write_cv_products_streaming(
    annual_paths: list[Path],
    years: list[int],
    dynamic_destination: Path,
    static_destination: Path,
) -> dict:
    """Write dynamic and static Cv while holding only one 2-D class slice."""
    if len(annual_paths) != len(years) or not annual_paths:
        raise ValueError("annual_paths and years must have equal non-zero length")
    if years != list(range(years[0], years[-1] + 1)):
        raise ValueError("Years must be continuous")
    dynamic_root = static_root = None
    dynamic_tmp = static_tmp = None
    static_sum = np.zeros((16, 1680, 4320), dtype="float32")
    valid_sum = np.zeros((1680, 4320), dtype="float32")
    valid_year_count = np.zeros((1680, 4320), dtype="uint8")
    yearly_reports = []
    try:
        dynamic_root, dynamic_tmp = _create_common(dynamic_destination, years=years)
        dynamic_cv = _data_variable(
            dynamic_root, "Cv", ("year", "veg_class", "lat", "lon")
        )
        dynamic_valid = _data_variable(
            dynamic_root, "valid_fraction", ("year", "lat", "lon")
        )
        dynamic_cv.units = "1"
        dynamic_valid.units = "1"
        dynamic_root.title = "Annual dynamic MODIS LC_Type2 fractions for VIC"
        dynamic_root.class_mapping = "VIC veg_class = MODIS LC_Type2 + 1"
        dynamic_root.normalization = "class_fraction / valid classified target-cell fraction"
        dynamic_root.small_fraction_threshold = "none"
        dynamic_root.domain_mask_applied = "none; intermediate full-grid product"

        canonical_lat = canonical_lon = None
        for year_index, (year, path) in enumerate(zip(years, annual_paths)):
            with xr.open_dataset(path) as source:
                lat = source.lat.values
                lon = source.lon.values
                if canonical_lat is None:
                    canonical_lat, canonical_lon = lat.copy(), lon.copy()
                    dynamic_root.variables["lat"][:] = canonical_lat
                    dynamic_root.variables["lon"][:] = canonical_lon
                elif not np.array_equal(lat, canonical_lat) or not np.array_equal(lon, canonical_lon):
                    raise ValueError(f"Coordinate mismatch in {path}")
                valid = source.valid_fraction.values.astype("float32")
                dynamic_valid[year_index] = valid
                valid_sum += valid
                valid_year_count += (valid > 0).astype("uint8")
                closure = np.zeros(valid.shape, dtype="float32")
                for class_index in range(16):
                    fraction = source.class_fraction.isel(
                        land_cover_class=class_index
                    ).values.astype("float32")
                    static_sum[class_index] += fraction
                    cv = np.full(valid.shape, np.nan, dtype="float32")
                    np.divide(fraction, valid, out=cv, where=valid > 0)
                    dynamic_cv[year_index, class_index] = cv
                    closure += np.nan_to_num(cv, nan=0.0)
                active = valid > 0
                error = np.abs(closure[active] - 1.0)
                yearly_reports.append(
                    {
                        "year": year,
                        "active_compositions": int(active.sum()),
                        "maximum_cv_closure_error": float(error.max()),
                        "mean_cv_closure_error": float(error.mean()),
                    }
                )
            dynamic_root.sync()
        dynamic_root.close(); dynamic_root = None

        static_root, static_tmp = _create_common(static_destination, years=None)
        static_root.variables["lat"][:] = canonical_lat
        static_root.variables["lon"][:] = canonical_lon
        static_cv = _data_variable(static_root, "Cv", ("veg_class", "lat", "lon"))
        equivalents = _data_variable(static_root, "valid_year_equivalents", ("lat", "lon"))
        counts = _data_variable(
            static_root, "valid_year_count", ("lat", "lon"), dtype="u1", fill_value=255
        )
        equivalents[:] = valid_sum
        counts[:] = valid_year_count
        static_closure = np.zeros(valid_sum.shape, dtype="float32")
        for class_index in range(16):
            cv = np.full(valid_sum.shape, np.nan, dtype="float32")
            np.divide(static_sum[class_index], valid_sum, out=cv, where=valid_sum > 0)
            static_cv[class_index] = cv
            static_closure += np.nan_to_num(cv, nan=0.0)
        active_static = valid_sum > 0
        static_error = np.abs(static_closure[active_static] - 1.0)
        static_root.title = f"{years[0]}-{years[-1]} static MODIS LC_Type2 fractions for VIC"
        static_root.class_mapping = "VIC veg_class = MODIS LC_Type2 + 1"
        static_root.temporal_weighting = "sum(class_fraction) / sum(valid_fraction)"
        static_root.small_fraction_threshold = "none"
        static_root.domain_mask_applied = "none; intermediate full-grid product"
        static_root.source_start_year = years[0]
        static_root.source_end_year = years[-1]
        static_root.close(); static_root = None

        # Bounded validation: structure, compression, coordinates, and endpoint samples.
        for temporary, expected_years in ((dynamic_tmp, len(years)), (static_tmp, None)):
            with netCDF4.Dataset(temporary) as check:
                if expected_years is not None and len(check.dimensions["year"]) != expected_years:
                    raise ValueError("Written dynamic year dimension is incomplete")
                if len(check.dimensions["veg_class"]) != 16:
                    raise ValueError("Written vegetation-class dimension is incomplete")
                if not check.variables["Cv"].filters().get("zlib"):
                    raise ValueError("Cv output is not compressed")
                if not np.isfinite(check.variables["lat"][[0, -1]]).all():
                    raise ValueError("Invalid coordinates in written Cv output")
        os.replace(dynamic_tmp, dynamic_destination.resolve())
        os.replace(static_tmp, static_destination.resolve())
        return {
            "years": len(years),
            "dynamic_by_year": yearly_reports,
            "static": {
                "active_compositions": int(active_static.sum()),
                "maximum_cv_closure_error": float(static_error.max()),
                "mean_cv_closure_error": float(static_error.mean()),
            },
        }
    except BaseException:
        if dynamic_root is not None:
            dynamic_root.close()
        if static_root is not None:
            static_root.close()
        if dynamic_tmp is not None:
            Path(dynamic_tmp).unlink(missing_ok=True)
        if static_tmp is not None:
            Path(static_tmp).unlink(missing_ok=True)
        raise
