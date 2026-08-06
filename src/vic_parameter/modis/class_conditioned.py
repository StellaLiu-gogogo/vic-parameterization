"""Aggregate continuous MODIS observations separately by vegetation class."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import rasterio
import xarray as xr
from rasterio.transform import from_origin
from rasterio.warp import Resampling, reproject

from vic_parameter.grid import RegularGrid, VIC_GLOBAL_5MIN_NOGL

from .continuous import (
    CONTINUOUS_PRODUCTS,
    decode_science,
    find_subdataset,
    quality_masks,
)
from .regrid import find_subdataset as find_land_cover_subdataset
from .regrid import target_window


def _grid_signature(source: rasterio.io.DatasetReader) -> tuple:
    return source.shape, tuple(source.transform), source.crs.to_wkt(), tuple(source.bounds)


def aggregate_by_vegetation_class(
    hdf_path: str | Path,
    land_cover_hdf: str | Path,
    *,
    product: str,
    oversample: int = 20,
    grid: RegularGrid = VIC_GLOBAL_5MIN_NOGL,
) -> xr.Dataset:
    """Aggregate one observation to target cell and native LC_Type2 class.

    MODIS LC_Type2 classes 0..15 are exposed as intermediate slots 1..16.
    These slots are not VIC classes; raw water remains slot 1 for provenance
    and must be excluded by the later Dropper VIC-14 remapping.
    Both class and science arrays are sampled on the same aligned geographic
    subgrid, preserving their pixel-level pairing during aggregation.
    """
    if product not in CONTINUOUS_PRODUCTS:
        raise ValueError(f"Unsupported product {product}")
    if oversample <= 0:
        raise ValueError("oversample must be positive")
    definition = CONTINUOUS_PRODUCTS[product]
    science_name = find_subdataset(hdf_path, definition.science_layer)
    land_cover_name = find_land_cover_subdataset(land_cover_hdf, "LC_Type2")
    strict_native, usable_native = quality_masks(hdf_path, product)

    with rasterio.open(science_name) as science, rasterio.open(land_cover_name) as land_cover:
        if _grid_signature(science) != _grid_signature(land_cover):
            raise ValueError("Science and MCD12Q1 land-cover grids are not exactly co-registered")
        raw = science.read(1)
        lc_native = land_cover.read(1)
        science_valid = (
            (raw >= definition.valid_min_raw)
            & (raw <= definition.valid_max_raw)
            & (raw != science.nodata)
        )
        lc_valid = lc_native <= 15
        strict_native &= science_valid & lc_valid
        usable_native &= science_valid & lc_valid

        window = target_window(science, grid)
        fine_height = window.height * oversample
        fine_width = window.width * oversample
        west = grid.lon_min + window.lon_start * grid.dlon
        north = grid.lat_min + window.lat_stop * grid.dlat
        fine_transform = from_origin(
            west, north, grid.dlon / oversample, grid.dlat / oversample
        )

        def warp(source_array: np.ndarray, nodata: int | float, dtype: str | np.dtype):
            destination = np.full((fine_height, fine_width), nodata, dtype=dtype)
            reproject(
                source_array,
                destination,
                src_transform=science.transform,
                src_crs=science.crs,
                dst_transform=fine_transform,
                dst_crs="EPSG:4326",
                src_nodata=nodata,
                dst_nodata=nodata,
                resampling=Resampling.nearest,
                init_dest_nodata=True,
            )
            return destination

        raw_fine = warp(raw, science.nodata, raw.dtype)
        lc_fine = warp(lc_native, 255, "uint8")
        strict_fine = warp(strict_native.astype("uint8"), 0, "uint8").astype(bool)
        usable_fine = warp(usable_native.astype("uint8"), 0, "uint8").astype(bool)

    decoded = decode_science(raw_fine, product)
    block_shape = (window.height, oversample, window.width, oversample)
    denominator = float(oversample**2)
    variables = {}
    for tier, quality in (("strict", strict_fine), ("usable", usable_fine)):
        means = np.full((16, window.height, window.width), np.nan, dtype="float32")
        counts = np.zeros((16, window.height, window.width), dtype="uint16")
        for source_class in range(16):
            selected = quality & (lc_fine == source_class)
            selected_blocks = selected.reshape(block_shape)
            count = selected_blocks.sum(axis=(1, 3), dtype="uint32")[::-1]
            total = np.where(selected, decoded, 0.0).reshape(block_shape).sum(
                axis=(1, 3), dtype="float64"
            )[::-1]
            np.divide(total, count, out=means[source_class], where=count > 0)
            counts[source_class] = count.astype("uint16")
        variables[f"{definition.output_name}_{tier}"] = (
            ("veg_class", "lat", "lon"), means, {"units": definition.units}
        )
        variables[f"class_valid_fraction_{tier}"] = (
            ("veg_class", "lat", "lon"),
            (counts / denominator).astype("float32"),
            {"units": "1"},
        )
        variables[f"class_valid_subcell_count_{tier}"] = (
            ("veg_class", "lat", "lon"), counts
        )

    dataset = xr.Dataset(
        variables,
        coords={
            "veg_class": np.arange(1, 17, dtype="int16"),
            "lat": grid.lat[window.lat_start:window.lat_stop],
            "lon": grid.lon[window.lon_start:window.lon_stop],
        },
        attrs={
            "title": f"{product} conditioned on MCD12Q1 LC_Type2 class",
            "source_file": str(Path(hdf_path).resolve()),
            "land_cover_file": str(Path(land_cover_hdf).resolve()),
            "land_cover_layer": "LC_Type2",
            "class_mapping": "intermediate veg_class slot = MODIS LC_Type2 raw class + 1; not VIC-ready",
            "vic14_mapping_required": (
                "raw 0 excluded; raw 1-11 -> VIC 1-11; raw 12+14 -> VIC 12; "
                "raw 13 -> VIC 13; raw 15 -> VIC 14"
            ),
            "target_crs": "EPSG:4326",
            "aggregation": "aligned subcell sampling grouped by native-pixel vegetation class",
            "oversample": oversample,
        },
    )
    dataset["veg_class"].attrs["source_modis_class"] = "veg_class - 1"
    dataset["veg_class"].attrs["status"] = "intermediate raw-class slot; not a VIC class"
    return dataset
