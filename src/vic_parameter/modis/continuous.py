"""QA-aware aggregation of continuous MODIS fields to the VIC grid."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import rasterio
import xarray as xr
from rasterio.transform import from_origin
from rasterio.warp import Resampling, reproject

from vic_parameter.grid import RegularGrid, VIC_GLOBAL_5MIN_NOGL

from .regrid import find_subdataset as find_land_cover_subdataset
from .regrid import target_window


@dataclass(frozen=True)
class ContinuousProduct:
    science_layer: str
    output_name: str
    units: str
    valid_min_raw: int
    valid_max_raw: int


CONTINUOUS_PRODUCTS = {
    "MCD15A2H_LAI": ContinuousProduct(
        "Lai_500m", "lai", "m2 m-2", 0, 100
    ),
    "MCD43A3_BSA": ContinuousProduct(
        "Albedo_BSA_shortwave", "albedo_bsa", "1", 0, 32766
    ),
    "MCD43A3_WSA": ContinuousProduct(
        "Albedo_WSA_shortwave", "albedo_wsa", "1", 0, 32766
    ),
    "MOD13A1_NDVI": ContinuousProduct(
        "500m 16 days NDVI", "ndvi", "1", -2000, 10000
    ),
}


def find_subdataset(hdf_path: str | Path, layer: str) -> str:
    """Find one exact HDF4 science or QA subdataset by its final name."""
    with rasterio.open(hdf_path) as container:
        matches = [name for name in container.subdatasets if name.rsplit(":", 1)[-1] == layer]
    if len(matches) != 1:
        raise ValueError(f"Expected one {layer} subdataset, found {len(matches)}")
    return matches[0]


def decode_science(raw: np.ndarray, product: str) -> np.ndarray:
    """Decode values using product-specific conventions verified in real HDFs."""
    values = raw.astype("float32")
    if product == "MCD15A2H_LAI":
        return values * np.float32(0.1)
    if product in {"MCD43A3_BSA", "MCD43A3_WSA"}:
        return values * np.float32(0.001)
    if product == "MOD13A1_NDVI":
        return values / np.float32(10000.0)
    raise ValueError(f"Unsupported continuous product: {product}")


def quality_masks(hdf_path: str | Path, product: str) -> tuple[np.ndarray, np.ndarray]:
    """Return strict and usable native-grid masks from documented QA flags."""
    if product == "MCD15A2H_LAI":
        with rasterio.open(find_subdataset(hdf_path, "FparLai_QC")) as source:
            primary = source.read(1)
        with rasterio.open(find_subdataset(hdf_path, "FparExtra_QC")) as source:
            extra = source.read(1)
        dead_detector = (primary >> 2) & 1
        cloud_state = (primary >> 3) & 3
        scf = (primary >> 5) & 7
        snow = (extra >> 2) & 1
        aerosol = (extra >> 3) & 1
        cirrus = (extra >> 4) & 1
        cloud = (extra >> 5) & 1
        shadow = (extra >> 6) & 1
        common = (
            (primary != 255)
            & (extra != 255)
            & (dead_detector == 0)
            & ((extra & 3) <= 1)
            & (snow == 0)
            & (cirrus == 0)
            & (cloud == 0)
            & (shadow == 0)
        )
        strict = common & (cloud_state == 0) & (scf == 0) & (aerosol == 0)
        usable = common & np.isin(cloud_state, (0, 3)) & (scf <= 3)
        return strict, usable

    if product in {"MCD43A3_BSA", "MCD43A3_WSA"}:
        layer = "BRDF_Albedo_Band_Mandatory_Quality_shortwave"
        with rasterio.open(find_subdataset(hdf_path, layer)) as source:
            quality = source.read(1)
        return quality == 0, quality <= 1

    if product == "MOD13A1_NDVI":
        with rasterio.open(find_subdataset(hdf_path, "500m 16 days VI Quality")) as source:
            detail = source.read(1)
        with rasterio.open(find_subdataset(hdf_path, "500m 16 days pixel reliability")) as source:
            reliability = source.read(1)
        modland = detail & 3
        usefulness = (detail >> 2) & 15
        aerosol = (detail >> 6) & 3
        adjacent_cloud = (detail >> 8) & 1
        mixed_cloud = (detail >> 10) & 1
        snow_ice = (detail >> 14) & 1
        shadow = (detail >> 15) & 1
        common = (
            (detail != 65535)
            & (reliability != 255)
            & (adjacent_cloud == 0)
            & (mixed_cloud == 0)
            & (snow_ice == 0)
            & (shadow == 0)
        )
        strict = (
            common
            & (reliability == 0)
            & (modland == 0)
            & (usefulness <= 2)
            & (aerosol <= 1)
        )
        usable = (
            common
            & (reliability <= 1)
            & (modland <= 1)
            & (usefulness <= 10)
            & (aerosol <= 2)
        )
        return strict, usable

    raise ValueError(f"Unsupported continuous product: {product}")


def aggregate_continuous(
    hdf_path: str | Path,
    *,
    product: str,
    oversample: int = 20,
    grid: RegularGrid = VIC_GLOBAL_5MIN_NOGL,
) -> xr.Dataset:
    """Aggregate one MODIS continuous field using aligned QA-filtered samples."""
    if product not in CONTINUOUS_PRODUCTS:
        raise ValueError(f"Unsupported product {product}")
    if oversample <= 0:
        raise ValueError("oversample must be positive")
    definition = CONTINUOUS_PRODUCTS[product]
    science_name = find_subdataset(hdf_path, definition.science_layer)
    strict_native, usable_native = quality_masks(hdf_path, product)
    with rasterio.open(science_name) as source:
        raw = source.read(1)
        window = target_window(source, grid)
        science_valid = (
            (raw >= definition.valid_min_raw)
            & (raw <= definition.valid_max_raw)
            & (raw != source.nodata)
        )
        strict_native &= science_valid
        usable_native &= science_valid
        fine_height = window.height * oversample
        fine_width = window.width * oversample
        west = grid.lon_min + window.lon_start * grid.dlon
        north = grid.lat_min + window.lat_stop * grid.dlat
        fine_transform = from_origin(
            west, north, grid.dlon / oversample, grid.dlat / oversample
        )
        raw_fine = np.zeros((fine_height, fine_width), dtype=raw.dtype)
        reproject(
            raw, raw_fine,
            src_transform=source.transform, src_crs=source.crs,
            dst_transform=fine_transform, dst_crs="EPSG:4326",
            src_nodata=source.nodata, dst_nodata=source.nodata,
            resampling=Resampling.nearest, init_dest_nodata=True,
        )
        masks = []
        for native in (strict_native, usable_native):
            fine = np.zeros((fine_height, fine_width), dtype="uint8")
            reproject(
                native.astype("uint8"), fine,
                src_transform=source.transform, src_crs=source.crs,
                dst_transform=fine_transform, dst_crs="EPSG:4326",
                src_nodata=0, dst_nodata=0,
                resampling=Resampling.nearest, init_dest_nodata=True,
            )
            masks.append(fine.astype(bool))

    decoded = decode_science(raw_fine, product)
    shape = (window.height, oversample, window.width, oversample)
    denominator = float(oversample**2)
    variables = {}
    for tier, mask in zip(("strict", "usable"), masks):
        blocks = mask.reshape(shape)
        counts = blocks.sum(axis=(1, 3), dtype="uint32")[::-1]
        sums = np.where(mask, decoded, 0.0).reshape(shape).sum(
            axis=(1, 3), dtype="float64"
        )[::-1]
        mean = np.full(counts.shape, np.nan, dtype="float32")
        np.divide(sums, counts, out=mean, where=counts > 0)
        variables[f"{definition.output_name}_{tier}"] = (
            ("lat", "lon"), mean, {"units": definition.units}
        )
        variables[f"valid_fraction_{tier}"] = (
            ("lat", "lon"), (counts / denominator).astype("float32"), {"units": "1"}
        )
        variables[f"valid_subcell_count_{tier}"] = (("lat", "lon"), counts)

    return xr.Dataset(
        variables,
        coords={
            "lat": grid.lat[window.lat_start:window.lat_stop],
            "lon": grid.lon[window.lon_start:window.lon_stop],
        },
        attrs={
            "title": f"{product} QA-aware aggregation on VIC 5 arc-minute grid",
            "product_status": "diagnostic_only_not_VIC_vegetation_parameter",
            "warning": "Production VIC fields must be conditioned on native-pixel land-cover class",
            "source_file": str(Path(hdf_path).resolve()),
            "source_layer": definition.science_layer,
            "target_crs": "EPSG:4326",
            "aggregation": "aligned nearest subcell sampling followed by arithmetic mean",
            "oversample": oversample,
        },
    )
