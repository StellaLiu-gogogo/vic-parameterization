#!/usr/bin/env python3
"""Stream class-conditioned MODIS tile products into one global mosaic."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from uuid import uuid4

import netCDF4
import numpy as np

from vic_parameter.modis.global_mosaic import (
    accumulate_weighted,
    aligned_overlap,
    regular_cell_centers,
)


PRODUCT_VARIABLES = {
    "MCD15A2H": "lai",
    "MOD13A1": "ndvi",
    "MCD43A3": "albedo_wsa",
}
TIERS = ("strict", "usable")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-root", type=Path, required=True)
    parser.add_argument("--tiles-file", type=Path, required=True)
    parser.add_argument("--product", choices=sorted(PRODUCT_VARIABLES), required=True)
    parser.add_argument("--year", type=int, default=2003)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--lat-min", type=float, default=-56.0)
    parser.add_argument("--lat-max", type=float, default=84.0)
    parser.add_argument("--lon-min", type=float, default=-180.0)
    parser.add_argument("--lon-max", type=float, default=180.0)
    parser.add_argument("--class-block", type=int, default=8)
    parser.add_argument("--compression-level", type=int, default=4)
    return parser.parse_args()


def _read_array(variable, key) -> np.ndarray:
    values = variable[key]
    if np.ma.isMaskedArray(values):
        values = values.filled(np.nan)
    return np.asarray(values)


def _input_paths(args: argparse.Namespace) -> list[Path]:
    tiles = [line.strip() for line in args.tiles_file.read_text().splitlines() if line.strip()]
    if not tiles or len(tiles) != len(set(tiles)):
        raise ValueError("Tile file must contain a non-empty unique tile list")
    paths = [
        args.input_root / f"{args.product}_{args.year}_{tile}_monthly.nc"
        for tile in tiles
    ]
    missing = [str(path) for path in paths if not path.is_file() or path.stat().st_size == 0]
    if missing:
        raise FileNotFoundError(f"Missing/empty tile products ({len(missing)}): {missing[:10]}")
    return paths


def _create_output(
    path: Path,
    *,
    args: argparse.Namespace,
    lat: np.ndarray,
    lon: np.ndarray,
    veg_class: np.ndarray,
) -> netCDF4.Dataset:
    dataset = netCDF4.Dataset(path, "w", format="NETCDF4")
    dataset.createDimension("month", 12)
    dataset.createDimension("veg_class", veg_class.size)
    dataset.createDimension("lat", lat.size)
    dataset.createDimension("lon", lon.size)
    month_var = dataset.createVariable("month", "i2", ("month",))
    class_var = dataset.createVariable("veg_class", "i2", ("veg_class",))
    lat_var = dataset.createVariable("lat", "f8", ("lat",))
    lon_var = dataset.createVariable("lon", "f8", ("lon",))
    month_var[:] = np.arange(1, 13, dtype="int16")
    class_var[:] = veg_class
    lat_var[:] = lat
    lon_var[:] = lon
    month_var.long_name = "calendar month"
    class_var.long_name = "IGBP vegetation class"
    lat_var.units = "degrees_north"
    lon_var.units = "degrees_east"

    chunks = (1, 1, min(120, lat.size), min(240, lon.size))
    compression = {
        "zlib": True,
        "complevel": args.compression_level,
        "shuffle": True,
        "fletcher32": True,
        "chunksizes": chunks,
    }
    variable = PRODUCT_VARIABLES[args.product]
    units = "m2 m-2" if variable == "lai" else "1"
    for tier in TIERS:
        value_var = dataset.createVariable(
            f"{variable}_{tier}", "f4",
            ("month", "veg_class", "lat", "lon"),
            fill_value=np.float32(np.nan), **compression,
        )
        support_var = dataset.createVariable(
            f"weighted_subcell_days_{tier}", "f4",
            ("month", "veg_class", "lat", "lon"),
            fill_value=np.float32(np.nan), **compression,
        )
        temporal_var = dataset.createVariable(
            f"valid_temporal_days_{tier}", "f4",
            ("month", "veg_class", "lat", "lon"),
            fill_value=np.float32(np.nan), **compression,
        )
        count_var = dataset.createVariable(
            f"tile_contribution_count_{tier}", "u2",
            ("month", "veg_class", "lat", "lon"),
            fill_value=False, **compression,
        )
        value_var.units = units
        support_var.long_name = "summed valid subcell-day support across tile fragments"
        temporal_var.long_name = "maximum valid temporal days among contributing tile fragments"
        count_var.long_name = "number of tile fragments with positive support"

    dataset.title = f"Global monthly class-conditioned {args.product}"
    dataset.product = args.product
    dataset.year = args.year
    dataset.spatial_resolution = "5 arcminutes"
    dataset.mosaic_weighting = "sum(tile mean * weighted_subcell_days) / sum(weighted_subcell_days)"
    dataset.overlap_policy = "support-weighted; contribution count retained"
    dataset.temporal_days_policy = "maximum across contributing tile fragments"
    dataset.qa_tiers = "strict and usable retained for production-tier decision"
    return dataset


def mosaic(args: argparse.Namespace) -> dict:
    if args.output.exists() or args.report.exists():
        raise FileExistsError("Refusing to overwrite global mosaic output/report")
    if not 1 <= args.class_block <= 16:
        raise ValueError("class-block must be between 1 and 16")
    if not 0 <= args.compression_level <= 9:
        raise ValueError("compression-level must be between 0 and 9")
    paths = _input_paths(args)
    lat = regular_cell_centers(args.lat_min, args.lat_max)
    lon = regular_cell_centers(args.lon_min, args.lon_max)

    with netCDF4.Dataset(paths[0]) as template:
        veg_class = np.asarray(template.variables["veg_class"][:], dtype="int16")
        if veg_class.size != 16:
            raise ValueError(f"Expected 16 vegetation classes, found {veg_class.size}")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    temporary_output = args.output.with_name(
        f".{args.output.name}.{uuid4().hex}.tmp.nc"
    )
    stats = {
        tier: {
            "supported_class_cells": 0,
            "overlap_class_cells": 0,
            "maximum_tile_contributions": 0,
            "minimum": None,
            "maximum": None,
        }
        for tier in TIERS
    }
    output = None
    try:
        output = _create_output(
            temporary_output, args=args, lat=lat, lon=lon, veg_class=veg_class
        )
        variable = PRODUCT_VARIABLES[args.product]
        for month_index in range(12):
            for class_start in range(0, veg_class.size, args.class_block):
                class_stop = min(class_start + args.class_block, veg_class.size)
                shape = (class_stop - class_start, lat.size, lon.size)
                accumulators = {
                    tier: {
                        "numerator": np.zeros(shape, dtype="float64"),
                        "support": np.zeros(shape, dtype="float64"),
                        "temporal": np.zeros(shape, dtype="float32"),
                        "count": np.zeros(shape, dtype="uint16"),
                    }
                    for tier in TIERS
                }
                for path in paths:
                    with netCDF4.Dataset(path) as tile:
                        if (
                            getattr(tile, "product", None) != args.product
                            or int(getattr(tile, "year", -1)) != args.year
                        ):
                            raise ValueError(f"Product/year mismatch in {path}")
                        tile_classes = np.asarray(tile.variables["veg_class"][:])
                        if not np.array_equal(tile_classes, veg_class):
                            raise ValueError(f"Vegetation classes differ in {path}")
                        lat_overlap = aligned_overlap(tile.variables["lat"][:], lat)
                        lon_overlap = aligned_overlap(tile.variables["lon"][:], lon)
                        if lat_overlap is None or lon_overlap is None:
                            continue
                        source_key = (
                            month_index,
                            slice(class_start, class_stop),
                            lat_overlap.source,
                            lon_overlap.source,
                        )
                        destination_key = (
                            slice(None),
                            lat_overlap.destination,
                            lon_overlap.destination,
                        )
                        for tier in TIERS:
                            target = accumulators[tier]
                            accumulate_weighted(
                                target["numerator"][destination_key],
                                target["support"][destination_key],
                                target["temporal"][destination_key],
                                target["count"][destination_key],
                                _read_array(tile.variables[f"{variable}_{tier}"], source_key),
                                _read_array(
                                    tile.variables[f"weighted_subcell_days_{tier}"],
                                    source_key,
                                ),
                                _read_array(
                                    tile.variables[f"valid_temporal_days_{tier}"],
                                    source_key,
                                ),
                            )

                output_key = (
                    month_index,
                    slice(class_start, class_stop),
                    slice(None),
                    slice(None),
                )
                for tier in TIERS:
                    target = accumulators[tier]
                    mean = np.full(shape, np.nan, dtype="float32")
                    np.divide(
                        target["numerator"],
                        target["support"],
                        out=mean,
                        where=target["support"] > 0,
                        casting="unsafe",
                    )
                    support = target["support"].astype("float32")
                    temporal = target["temporal"]
                    count = target["count"]
                    output.variables[f"{variable}_{tier}"][output_key] = mean
                    output.variables[f"weighted_subcell_days_{tier}"][output_key] = support
                    output.variables[f"valid_temporal_days_{tier}"][output_key] = temporal
                    output.variables[f"tile_contribution_count_{tier}"][output_key] = count
                    valid = support > 0
                    tier_stats = stats[tier]
                    tier_stats["supported_class_cells"] += int(valid.sum())
                    tier_stats["overlap_class_cells"] += int((count > 1).sum())
                    tier_stats["maximum_tile_contributions"] = max(
                        tier_stats["maximum_tile_contributions"], int(count.max())
                    )
                    if valid.any():
                        block_min = float(np.nanmin(mean))
                        block_max = float(np.nanmax(mean))
                        tier_stats["minimum"] = (
                            block_min if tier_stats["minimum"] is None
                            else min(tier_stats["minimum"], block_min)
                        )
                        tier_stats["maximum"] = (
                            block_max if tier_stats["maximum"] is None
                            else max(tier_stats["maximum"], block_max)
                        )
                output.sync()
        output.close()
        output = None
        with netCDF4.Dataset(temporary_output) as check:
            if (
                len(check.dimensions["month"]) != 12
                or len(check.dimensions["veg_class"]) != 16
                or len(check.dimensions["lat"]) != lat.size
                or len(check.dimensions["lon"]) != lon.size
            ):
                raise ValueError("Written global mosaic has incorrect dimensions")
        report = {
            "schema_version": 1,
            "product": args.product,
            "year": args.year,
            "variable": variable,
            "tile_count": len(paths),
            "tiles_file": str(args.tiles_file.resolve()),
            "output": str(args.output.resolve()),
            "grid": {
                "lat_cells": int(lat.size),
                "lon_cells": int(lon.size),
                "lat_edges": [args.lat_min, args.lat_max],
                "lon_edges": [args.lon_min, args.lon_max],
                "resolution_degrees": 1.0 / 12.0,
            },
            "mosaic_weighting": "sum(mean * weighted_subcell_days) / sum(weighted_subcell_days)",
            "stats": stats,
        }
        os.replace(temporary_output, args.output)
        temporary_report = args.report.with_name(
            f".{args.report.name}.{uuid4().hex}.tmp"
        )
        temporary_report.write_text(
            json.dumps(report, indent=2, sort_keys=True) + "\n"
        )
        os.replace(temporary_report, args.report)
        return report
    except BaseException:
        if output is not None:
            output.close()
        temporary_output.unlink(missing_ok=True)
        raise


def main() -> None:
    report = mosaic(parse_args())
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
