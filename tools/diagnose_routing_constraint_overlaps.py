#!/usr/bin/env python3
"""Locate cross-region HydroBASINS raster overlaps without modifying rasters."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

import netCDF4
import numpy as np
import rasterio
from osgeo import ogr
from rasterio.windows import Window

from vic_parameter.routing_constraint_archive import BASIN_REGIONS, write_json_new


def feature_ids_at_centres(shape: Path, points: list[tuple[float, float]]) -> list[list[int]]:
    vector = ogr.Open(str(shape), 0)
    layer = vector.GetLayer(0)
    result = []
    for lon, lat in points:
        layer.SetSpatialFilterRect(lon, lat, lon, lat)
        ids = []
        for feature in layer:
            geometry = feature.GetGeometryRef()
            point = ogr.Geometry(ogr.wkbPoint)
            point.AddPoint_2D(lon, lat)
            if geometry.Intersects(point):
                ids.append(int(feature.GetField("HYBAS_ID")))
        result.append(sorted(set(ids)))
    layer.SetSpatialFilter(None)
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--coverage", type=Path, required=True)
    parser.add_argument("--basin-raster", type=Path, required=True)
    parser.add_argument("--direction", type=Path, required=True)
    parser.add_argument("--domain", type=Path, required=True)
    parser.add_argument("--extracted", type=Path, required=True)
    parser.add_argument("--output-json", type=Path, required=True)
    args = parser.parse_args()

    with rasterio.open(args.coverage) as coverage:
        values = coverage.read(1)
        rows, cols = np.where(values > 1)
        points = [coverage.xy(int(row), int(col)) for row, col in zip(rows, cols)]
        transform = list(coverage.transform)[:6]
    with rasterio.open(args.basin_raster) as basin:
        basin_ids = np.array(
            [
                basin.read(1, window=Window(int(col), int(row), 1, 1))[0, 0]
                for row, col in zip(rows, cols)
            ],
            dtype=np.uint64,
        )
    with rasterio.open(args.direction) as direction:
        direction_values = np.array(
            [
                direction.read(1, window=Window(int(col), int(row), 1, 1))[0, 0]
                for row, col in zip(rows, cols)
            ],
            dtype=np.uint8,
        )
        direction_land = direction_values != direction.nodata
    with netCDF4.Dataset(args.domain) as domain:
        active_south = np.ma.filled(domain["mask"][:], 0).astype(bool)
    active = active_south[
        active_south.shape[0] - 1 - rows // 10,
        cols // 10,
    ]

    region_hits = {index: [] for index in range(len(points))}
    for region in BASIN_REGIONS:
        shape = (
            args.extracted
            / "hydrobasins"
            / region
            / f"hybas_{region}_lev12_v1c.shp"
        )
        for index, ids in enumerate(feature_ids_at_centres(shape, points)):
            for basin_id in ids:
                region_hits[index].append((region, basin_id))
    pair_counts = Counter()
    region_counts = Counter()
    unique_id_counts = Counter()
    records = []
    for index, (row, col) in enumerate(zip(rows, cols)):
        hits = sorted(region_hits[index])
        regions = sorted({region for region, _ in hits})
        region_counts.update(regions)
        unique_id_counts[len({basin_id for _, basin_id in hits})] += 1
        for first in range(len(regions)):
            for second in range(first + 1, len(regions)):
                pair_counts[f"{regions[first]}-{regions[second]}"] += 1
        records.append(
            {
                "row": int(row),
                "col": int(col),
                "lon": float(points[index][0]),
                "lat": float(points[index][1]),
                "coverage_count": int(values[row, col]),
                "stored_basin_id": int(basin_ids[index]),
                "region_basin_hits": [
                    {"region": region, "basin_id": basin_id}
                    for region, basin_id in hits
                ],
                "vic_active": bool(active[index]),
                "direction_land": bool(direction_land[index]),
                "direction_code": int(direction_values[index]),
            }
        )
    report = {
        "coverage": str(args.coverage),
        "basin_raster": str(args.basin_raster),
        "grid_transform": transform,
        "overlap_pixels": len(records),
        "vic_active_overlap_pixels": int(active.sum()),
        "direction_land_overlap_pixels": int(direction_land.sum()),
        "region_pair_counts": dict(sorted(pair_counts.items())),
        "region_counts": dict(sorted(region_counts.items())),
        "unique_hybas_id_count_distribution": {
            str(key): value for key, value in sorted(unique_id_counts.items())
        },
        "records": records,
        "read_only": True,
    }
    write_json_new(args.output_json, report)


if __name__ == "__main__":
    main()
