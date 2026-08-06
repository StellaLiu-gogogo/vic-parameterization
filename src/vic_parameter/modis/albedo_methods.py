"""Dropper-compatible WSA albedo weighting for method comparison."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import rasterio
import xarray as xr
from rasterio.transform import from_origin
from rasterio.warp import Resampling, reproject

from vic_parameter.grid import RegularGrid, VIC_GLOBAL_5MIN_NOGL

from .class_conditioned import _grid_signature
from .continuous import decode_science, find_subdataset
from .regrid import find_subdataset as find_land_cover_subdataset
from .regrid import target_window


def dropper_albedo_weights(lai_hdf: str | Path, albedo_hdf: str | Path) -> np.ndarray:
    """Reproduce the effective legacy LAI-QC plus MCD43 quality weights."""
    with rasterio.open(find_subdataset(lai_hdf, "FparLai_QC")) as source:
        primary = source.read(1)
    with rasterio.open(find_subdataset(lai_hdf, "FparExtra_QC")) as source:
        extra = source.read(1)
    with rasterio.open(
        find_subdataset(albedo_hdf, "BRDF_Albedo_Band_Mandatory_Quality_shortwave")
    ) as source:
        albedo_quality = source.read(1)
    scf = (primary >> 5) & 7
    weight = np.ones(primary.shape, dtype="float32")
    # Match get_LAI_QC_weight_quality() in Dropper's Rcpp code.
    weight[((extra >> 1) & 1) == 1] = 0.0
    weight[((extra >> 2) & 1) == 1] = 0.0
    weight[scf == 4] = 0.0
    weight[np.isin(scf, (2, 3)) & (weight > 0)] = 0.15
    weight[(scf == 1) & (weight > 0)] = 0.9
    weight[(primary == 255) | (extra == 255) | (albedo_quality == 255)] = 0.0
    weight[(albedo_quality != 0) & (weight > 0.15)] = 0.15
    return weight


def aggregate_dropper_albedo(
    albedo_hdf: str | Path,
    lai_hdf: str | Path,
    land_cover_hdf: str | Path,
    *,
    oversample: int = 20,
    grid: RegularGrid = VIC_GLOBAL_5MIN_NOGL,
) -> xr.Dataset:
    science_name = find_subdataset(albedo_hdf, "Albedo_WSA_shortwave")
    lc_name = find_land_cover_subdataset(land_cover_hdf, "LC_Type2")
    native_weight = dropper_albedo_weights(lai_hdf, albedo_hdf)
    with rasterio.open(science_name) as science, rasterio.open(lc_name) as land_cover:
        if _grid_signature(science) != _grid_signature(land_cover):
            raise ValueError("Albedo and land-cover grids are not co-registered")
        raw = science.read(1)
        lc = land_cover.read(1)
        valid = (raw >= 0) & (raw <= 32766) & (lc <= 15)
        native_weight[~valid] = 0.0
        window = target_window(science, grid)
        height, width = window.height * oversample, window.width * oversample
        west = grid.lon_min + window.lon_start * grid.dlon
        north = grid.lat_min + window.lat_stop * grid.dlat
        transform = from_origin(west, north, grid.dlon / oversample, grid.dlat / oversample)

        def warp(array, nodata, dtype):
            out = np.full((height, width), nodata, dtype=dtype)
            reproject(
                array, out, src_transform=science.transform, src_crs=science.crs,
                dst_transform=transform, dst_crs="EPSG:4326", src_nodata=nodata,
                dst_nodata=nodata, resampling=Resampling.nearest, init_dest_nodata=True,
            )
            return out

        raw_fine = warp(raw, science.nodata, raw.dtype)
        lc_fine = warp(lc, 255, "uint8")
        weight_fine = warp(native_weight, -1.0, "float32")
    weight_fine[weight_fine < 0] = 0
    values = decode_science(raw_fine, "MCD43A3_WSA")
    shape = (window.height, oversample, window.width, oversample)
    means = np.full((16, window.height, window.width), np.nan, dtype="float32")
    weight_sum = np.zeros_like(means)
    for source_class in range(16):
        weights = np.where(lc_fine == source_class, weight_fine, 0.0)
        denominator = weights.reshape(shape).sum(axis=(1, 3), dtype="float64")[::-1]
        numerator = (values * weights).reshape(shape).sum(axis=(1, 3), dtype="float64")[::-1]
        np.divide(numerator, denominator, out=means[source_class], where=denominator > 0)
        weight_sum[source_class] = denominator.astype("float32")
    return xr.Dataset(
        {
            "albedo_wsa_dropper": (("veg_class", "lat", "lon"), means, {"units": "1"}),
            "dropper_weight_sum": (("veg_class", "lat", "lon"), weight_sum),
        },
        coords={
            "veg_class": np.arange(1, 17, dtype="int16"),
            "lat": grid.lat[window.lat_start:window.lat_stop],
            "lon": grid.lon[window.lon_start:window.lon_stop],
        },
        attrs={
            "method": "Dropper-compatible LAI-QC weights capped by MCD43 mandatory quality",
            "class_mapping": "intermediate veg_class slot = MODIS LC_Type2 raw class + 1; not VIC-ready",
            "oversample": oversample,
        },
    )
