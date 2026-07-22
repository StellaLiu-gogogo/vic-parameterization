"""Streaming annual MCD12Q1 aggregation without persistent tile products."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable
from urllib.parse import urlparse

import numpy as np
import xarray as xr

from vic_parameter.grid import RegularGrid, VIC_GLOBAL_5MIN_NOGL

from .regrid import aggregate_land_cover


def _canonical_slice(values: np.ndarray, canonical: np.ndarray) -> slice:
    """Resolve an exact contiguous subset of canonical cell centres."""
    start = int(np.searchsorted(canonical, values[0] - 1e-10))
    stop = start + values.size
    if stop > canonical.size or not np.allclose(
        values, canonical[start:stop], rtol=0.0, atol=1e-10
    ):
        raise ValueError("Tile coordinates are not an exact canonical-grid subset")
    return slice(start, stop)


def aggregate_land_cover_year(
    hdf_paths: Iterable[str | Path],
    *,
    year: int,
    layer: str = "LC_Type2",
    classes: tuple[int, ...] = tuple(range(16)),
    oversample: int = 40,
    grid: RegularGrid = VIC_GLOBAL_5MIN_NOGL,
) -> tuple[xr.Dataset, dict[str, float | int]]:
    """Sequentially aggregate and mosaic a complete annual set of HDF tiles."""
    paths = [Path(path).resolve() for path in hdf_paths]
    if not paths:
        raise ValueError("No HDF inputs supplied")
    if len(paths) != len(set(paths)):
        raise ValueError("Duplicate HDF paths supplied")

    fractions = np.zeros(
        (len(classes), grid.nlat, grid.nlon), dtype="float32"
    )
    valid_fraction = np.zeros((grid.nlat, grid.nlon), dtype="float32")
    tile_fraction = np.zeros((grid.nlat, grid.nlon), dtype="float32")
    contribution_count = np.zeros((grid.nlat, grid.nlon), dtype="uint8")
    skipped_nonintersecting: list[str] = []

    for path in paths:
        try:
            tile = aggregate_land_cover(
                path,
                layer=layer,
                classes=classes,
                oversample=oversample,
                grid=grid,
            )
        except ValueError as error:
            if str(error) != "MODIS tile does not intersect the configured VIC grid":
                raise
            skipped_nonintersecting.append(path.name)
            continue
        ys = _canonical_slice(tile.lat.values, grid.lat)
        xs = _canonical_slice(tile.lon.values, grid.lon)
        fractions[:, ys, xs] += tile.class_fraction.values
        valid_fraction[ys, xs] += tile.valid_fraction.values
        tile_fraction[ys, xs] += tile.tile_fraction.values
        contribution_count[ys, xs] += (tile.tile_fraction.values > 0).astype("uint8")
        tile.close()

    tolerance = 1.0 / oversample**2 + 1e-6
    maximum_tile_fraction = float(tile_fraction.max())
    if maximum_tile_fraction > 1.0 + tolerance:
        raise ValueError(
            f"Overlapping MODIS footprints: maximum tile fraction {maximum_tile_fraction}"
        )
    if np.any(valid_fraction > tile_fraction + tolerance):
        raise ValueError("Valid fraction exceeds geometric tile coverage")

    closure_error = np.abs(
        fractions.sum(axis=0, dtype="float64") - valid_fraction
    )
    maximum_closure_error = float(closure_error.max())
    if maximum_closure_error > 2e-5:
        raise ValueError(f"Class-fraction closure error {maximum_closure_error}")

    dominant = np.full((grid.nlat, grid.nlon), 255, dtype="uint8")
    active = valid_fraction > 0
    dominant[active] = np.asarray(classes, dtype="uint8")[
        np.argmax(fractions[:, active], axis=0)
    ]
    dataset = xr.Dataset(
        {
            "class_fraction": (
                ("land_cover_class", "lat", "lon"),
                fractions,
                {"units": "1", "valid_min": 0.0, "valid_max": 1.0},
            ),
            "valid_fraction": (
                ("lat", "lon"),
                valid_fraction,
                {"units": "1", "valid_min": 0.0, "valid_max": 1.0},
            ),
            "tile_fraction": (
                ("lat", "lon"),
                tile_fraction,
                {"units": "1", "valid_min": 0.0, "valid_max": 1.0},
            ),
            "source_tile_count": (("lat", "lon"), contribution_count),
            "dominant_class": (("lat", "lon"), dominant),
        },
        coords={
            "land_cover_class": np.asarray(classes, dtype="int16"),
            "lat": grid.lat,
            "lon": grid.lon,
        },
        attrs={
            "title": "Annual MCD12Q1 land-cover fractions on VIC 5 arc-minute grid",
            "year": year,
            "source_layer": layer,
            "source_tile_count": len(paths),
            "intersecting_source_tile_count": len(paths) - len(skipped_nonintersecting),
            "skipped_nonintersecting_tiles": ",".join(skipped_nonintersecting),
            "target_crs": "EPSG:4326",
            "aggregation": "aligned categorical supersampling and tile summation",
            "antimeridian_policy": "full-longitude target window for crossing tiles",
            "oversample": oversample,
        },
    )
    statistics: dict[str, float | int] = {
        "source_tiles": len(paths),
        "intersecting_source_tiles": len(paths) - len(skipped_nonintersecting),
        "skipped_nonintersecting_tiles": len(skipped_nonintersecting),
        "active_target_cells": int(active.sum()),
        "maximum_tile_fraction": maximum_tile_fraction,
        "maximum_valid_fraction": float(valid_fraction.max()),
        "maximum_fraction_closure_error": maximum_closure_error,
        "maximum_source_tile_count": int(contribution_count.max()),
    }
    return dataset, statistics


def inventory_paths(
    inventory: dict,
    year: int,
    raw_root: str | Path,
) -> list[Path]:
    """Resolve and require every canonical file listed for one year."""
    items = [item for item in inventory["granules"] if item["year"] == year]
    if not items:
        raise ValueError(f"Inventory contains no granules for {year}")
    tiles = [item["tile"] for item in items]
    if len(tiles) != len(set(tiles)):
        raise ValueError(f"Inventory has duplicate tiles for {year}")
    root = Path(raw_root).resolve()
    paths = [
        root
        / item["product"]
        / str(year)
        / item["tile"]
        / Path(urlparse(item["url"]).path).name
        for item in items
    ]
    missing = [str(path) for path in paths if not path.is_file()]
    if missing:
        raise FileNotFoundError(
            f"Missing {len(missing)} of {len(paths)} expected HDF inputs; first: {missing[0]}"
        )
    return paths
