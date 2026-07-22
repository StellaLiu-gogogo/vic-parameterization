"""Projection-aware MODIS categorical aggregation onto the VIC grid."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import rasterio
import xarray as xr
from rasterio.transform import from_origin
from rasterio.warp import Resampling, reproject, transform_bounds
from pyproj import Transformer

from vic_parameter.grid import RegularGrid, VIC_GLOBAL_5MIN_NOGL

SUBDATASET_PATTERN = re.compile(r"MCD12Q1:(?P<layer>LC_Type[1-5])$")


@dataclass(frozen=True)
class TargetWindow:
    lon_start: int
    lon_stop: int
    lat_start: int
    lat_stop: int

    @property
    def width(self) -> int:
        return self.lon_stop - self.lon_start

    @property
    def height(self) -> int:
        return self.lat_stop - self.lat_start


def find_subdataset(hdf_path: str | Path, layer: str = "LC_Type2") -> str:
    """Return the unique HDF4 subdataset name for a land-cover layer."""
    if layer not in {f"LC_Type{i}" for i in range(1, 6)}:
        raise ValueError(f"Unsupported MCD12Q1 layer: {layer}")
    with rasterio.open(hdf_path) as container:
        matches = [name for name in container.subdatasets if name.endswith(f":{layer}")]
    if len(matches) != 1:
        raise ValueError(f"Expected one {layer} subdataset, found {len(matches)}")
    return matches[0]


def target_window(
    source: rasterio.io.DatasetReader,
    grid: RegularGrid = VIC_GLOBAL_5MIN_NOGL,
) -> TargetWindow:
    """Find the smallest canonical target window covering a curved MODIS tile."""
    left, bottom, right, top = transform_bounds(
        source.crs, "EPSG:4326", *source.bounds, densify_pts=101
    )
    # GDAL represents an antimeridian-crossing footprint with left > right.
    # A TargetWindow is contiguous, so use the full canonical longitude span
    # for these uncommon high-latitude tiles. The footprint reprojection below
    # still masks pixels outside the curved source tile.
    if left > right:
        lon_start, lon_stop = 0, grid.nlon
    else:
        lon_start = max(0, int(np.floor((left - grid.lon_min) / grid.dlon)))
        lon_stop = min(grid.nlon, int(np.ceil((right - grid.lon_min) / grid.dlon)))
    lat_start = max(0, int(np.floor((bottom - grid.lat_min) / grid.dlat)))
    lat_stop = min(grid.nlat, int(np.ceil((top - grid.lat_min) / grid.dlat)))
    if lon_start >= lon_stop or lat_start >= lat_stop:
        raise ValueError("MODIS tile does not intersect the configured VIC grid")
    return TargetWindow(lon_start, lon_stop, lat_start, lat_stop)


def aggregate_land_cover(
    hdf_path: str | Path,
    *,
    layer: str = "LC_Type2",
    classes: tuple[int, ...] = tuple(range(16)),
    oversample: int = 20,
    grid: RegularGrid = VIC_GLOBAL_5MIN_NOGL,
) -> xr.Dataset:
    """Aggregate categorical MODIS pixels by supersampled target-cell area.

    The MODIS sinusoidal tile is nearest-neighbour reprojected to a geographic
    grid whose cells divide each VIC cell exactly. Class counts on that fine
    grid become full-target-cell area fractions. Values outside the tile and
    source nodata remain invalid, so adjacent tile contributions can later be
    added without normalising each tile edge independently.
    """
    if oversample <= 0:
        raise ValueError("oversample must be positive")
    subdataset = find_subdataset(hdf_path, layer)
    with rasterio.open(subdataset) as source:
        window = target_window(source, grid)
        source_data = source.read(1)
        source_nodata = int(source.nodata if source.nodata is not None else 255)

        fine_height = window.height * oversample
        fine_width = window.width * oversample
        west = grid.lon_min + window.lon_start * grid.dlon
        north = grid.lat_min + window.lat_stop * grid.dlat
        fine_transform = from_origin(
            west,
            north,
            grid.dlon / oversample,
            grid.dlat / oversample,
        )
        fine = np.full((fine_height, fine_width), source_nodata, dtype="uint8")
        reproject(
            source=source_data,
            destination=fine,
            src_transform=source.transform,
            src_crs=source.crs,
            src_nodata=source_nodata,
            dst_transform=fine_transform,
            dst_crs="EPSG:4326",
            dst_nodata=source_nodata,
            resampling=Resampling.nearest,
            init_dest_nodata=True,
        )
        footprint = np.zeros((fine_height, fine_width), dtype="uint8")
        reproject(
            source=np.ones(source_data.shape, dtype="uint8"),
            destination=footprint,
            src_transform=source.transform,
            src_crs=source.crs,
            dst_transform=fine_transform,
            dst_crs="EPSG:4326",
            dst_nodata=0,
            resampling=Resampling.nearest,
            init_dest_nodata=True,
        )

    # Convert north-to-south raster rows into blocks, count fine pixels per
    # canonical cell, then flip to VIC's south-to-north latitude order.
    blocks = fine.reshape(window.height, oversample, window.width, oversample)
    footprint_blocks = footprint.reshape(
        window.height, oversample, window.width, oversample
    )
    denominator = float(oversample**2)
    fractions = np.stack(
        [(blocks == value).sum(axis=(1, 3), dtype="uint32") / denominator for value in classes]
    ).astype("float32")
    fractions = fractions[:, ::-1, :]
    valid_fraction = np.clip(fractions.sum(axis=0, dtype="float64"), 0.0, 1.0).astype(
        "float32"
    )
    tile_fraction = (
        footprint_blocks.sum(axis=(1, 3), dtype="uint32") / denominator
    ).astype("float32")[::-1, :]
    dominant = np.full(valid_fraction.shape, 255, dtype="uint8")
    valid = valid_fraction > 0
    dominant[valid] = np.asarray(classes, dtype="uint8")[
        np.argmax(fractions[:, valid], axis=0)
    ]

    lon = grid.lon[window.lon_start : window.lon_stop]
    lat = grid.lat[window.lat_start : window.lat_stop]
    result = xr.Dataset(
        data_vars={
            "class_fraction": (("land_cover_class", "lat", "lon"), fractions),
            "valid_fraction": (("lat", "lon"), valid_fraction),
            "tile_fraction": (("lat", "lon"), tile_fraction),
            "dominant_class": (("lat", "lon"), dominant),
        },
        coords={
            "land_cover_class": np.asarray(classes, dtype="int16"),
            "lat": lat,
            "lon": lon,
        },
        attrs={
            "title": "MCD12Q1 land-cover contribution on VIC 5 arc-minute grid",
            "source_file": str(Path(hdf_path).resolve()),
            "source_layer": layer,
            "source_crs": "MODIS sinusoidal, sphere radius 6371007.181 m",
            "target_crs": "EPSG:4326",
            "aggregation": "nearest reprojection on aligned supersampled target grid",
            "oversample": oversample,
            "fraction_basis": "fraction of full VIC target-cell area",
        },
    )
    result["class_fraction"].attrs.update(units="1", valid_min=0.0, valid_max=1.0)
    result["valid_fraction"].attrs.update(units="1", valid_min=0.0, valid_max=1.0)
    result["tile_fraction"].attrs.update(
        units="1",
        valid_min=0.0,
        valid_max=1.0,
        long_name="fraction of full VIC cell geometrically covered by this MODIS tile",
    )
    result["dominant_class"].attrs.update(
        long_name=f"dominant {layer} class", flag_values=np.asarray(classes, dtype="uint8")
    )
    return result


def aggregate_land_cover_legacy_centres(
    hdf_path: str | Path,
    *,
    layer: str = "LC_Type2",
    classes: tuple[int, ...] = tuple(range(16)),
    grid: RegularGrid = VIC_GLOBAL_5MIN_NOGL,
) -> xr.Dataset:
    """Reproduce the legacy R/C++ centre assignment for comparison only."""
    subdataset = find_subdataset(hdf_path, layer)
    with rasterio.open(subdataset) as source:
        window = target_window(source, grid)
        source_data = source.read(1)
        source_nodata = int(source.nodata if source.nodata is not None else 255)
        transformer = Transformer.from_crs(source.crs, "EPSG:4326", always_xy=True)
        output = np.zeros((len(classes), window.height, window.width), dtype="float64")
        class_lookup = {value: index for index, value in enumerate(classes)}
        x_centres = source.transform.c + (np.arange(source.width) + 0.5) * source.transform.a
        cellsize_y = 1.0 / 240.0
        for row in range(source.height):
            y_centre = source.transform.f + (row + 0.5) * source.transform.e
            lon, lat = transformer.transform(x_centres, np.full(source.width, y_centre))
            lon_index = np.floor((lon - grid.lon_min) / grid.dlon).astype("int64")
            lat_index = np.floor((lat - grid.lat_min) / grid.dlat).astype("int64")
            values = source_data[row]
            inside = (
                (lon_index >= window.lon_start)
                & (lon_index < window.lon_stop)
                & (lat_index >= window.lat_start)
                & (lat_index < window.lat_stop)
                & (values != source_nodata)
            )
            if not np.any(inside):
                continue
            # Match the old C++ degree-area approximation.
            lat_for_x = (
                lat - 0.5 * cellsize_y
                if source.bounds.bottom >= 0
                else lat + 0.5 * cellsize_y
            )
            weights = (cellsize_y / (240.0 * np.cos(np.deg2rad(lat_for_x)))) / (
                grid.dlon * grid.dlat
            )
            local_y = lat_index - window.lat_start
            local_x = lon_index - window.lon_start
            for value, class_index in class_lookup.items():
                selected = inside & (values == value)
                np.add.at(
                    output[class_index],
                    (local_y[selected], local_x[selected]),
                    weights[selected],
                )

    fractions = output.astype("float32")
    coverage = fractions.sum(axis=0, dtype="float64").astype("float32")
    dominant = np.full(coverage.shape, 255, dtype="uint8")
    active = coverage > 0
    dominant[active] = np.asarray(classes, dtype="uint8")[
        np.argmax(fractions[:, active], axis=0)
    ]
    return xr.Dataset(
        {
            "class_fraction": (("land_cover_class", "lat", "lon"), fractions),
            "valid_fraction": (("lat", "lon"), coverage),
            "dominant_class": (("lat", "lon"), dominant),
        },
        coords={
            "land_cover_class": np.asarray(classes, dtype="int16"),
            "lat": grid.lat[window.lat_start : window.lat_stop],
            "lon": grid.lon[window.lon_start : window.lon_stop],
        },
        attrs={"aggregation": "legacy R/C++ centre assignment reproduction"},
    )


def convergence_statistics(coarse: xr.Dataset, fine: xr.Dataset) -> dict[str, float]:
    """Compare two oversampling levels on their common canonical coordinates."""
    coarse, fine = xr.align(coarse, fine, join="exact")
    difference = np.abs(coarse["class_fraction"].values - fine["class_fraction"].values)
    active = fine["valid_fraction"].values > 0
    dominant_match = (
        coarse["dominant_class"].values[active]
        == fine["dominant_class"].values[active]
    )
    return {
        "class_fraction_mean_abs_difference": float(np.mean(difference[:, active])),
        "class_fraction_max_abs_difference": float(np.max(difference[:, active])),
        "dominant_class_agreement": float(np.mean(dominant_match)),
        "active_target_cells": int(active.sum()),
    }
