#!/usr/bin/env python3
"""Rasterize audited routing constraints exactly onto HydroSHEDS 30″."""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import netCDF4
import numpy as np
import rasterio
from osgeo import gdal, ogr
from rasterio.windows import Window

from vic_parameter.routing_constraint_archive import BASIN_REGIONS, write_json_new

gdal.UseExceptions()


def assert_reference_contract(direction: Path, accumulation: Path) -> dict:
    with rasterio.open(direction) as flow, rasterio.open(accumulation) as acc:
        if flow.shape != acc.shape or flow.transform != acc.transform:
            raise ValueError("DIR and ACC grid shape/transform differ")
        if flow.crs != acc.crs or flow.bounds != acc.bounds:
            raise ValueError("DIR and ACC CRS/bounds differ")
        if flow.shape != (16800, 43200):
            raise ValueError(f"unexpected HydroSHEDS 30s shape: {flow.shape}")
        expected = rasterio.Affine(1 / 120, 0, -180, 0, -1 / 120, 84)
        if not flow.transform.almost_equals(expected):
            raise ValueError(f"unexpected HydroSHEDS transform: {flow.transform}")
        if flow.crs is None or flow.crs.to_epsg() != 4326:
            raise ValueError(f"unexpected HydroSHEDS CRS: {flow.crs}")
        return {
            "shape": list(flow.shape),
            "transform": list(flow.transform)[:6],
            "crs": flow.crs.to_string(),
            "bounds": list(flow.bounds),
            "direction_nodata": flow.nodata,
            "accumulation_nodata": acc.nodata,
        }


def _create_output(path: Path, reference: Path, data_type: int, nodata: int):
    if path.exists():
        raise FileExistsError(f"refusing to overwrite {path}")
    source = gdal.Open(str(reference), gdal.GA_ReadOnly)
    driver = gdal.GetDriverByName("GTiff")
    dataset = driver.Create(
        str(path),
        source.RasterXSize,
        source.RasterYSize,
        1,
        data_type,
        options=[
            "TILED=YES",
            "BLOCKXSIZE=512",
            "BLOCKYSIZE=512",
            "COMPRESS=DEFLATE",
            "PREDICTOR=2",
            "ZLEVEL=6",
            "BIGTIFF=YES",
            "SPARSE_OK=TRUE",
        ],
    )
    dataset.SetGeoTransform(source.GetGeoTransform())
    dataset.SetProjection(source.GetProjection())
    band = dataset.GetRasterBand(1)
    band.SetNoDataValue(nodata)
    band.Fill(nodata)
    return dataset


def _rasterize_attribute(dataset, shape: Path, attribute: str, options=()):
    vector = ogr.Open(str(shape), 0)
    if vector is None:
        raise ValueError(f"cannot open vector {shape}")
    layer = vector.GetLayer(0)
    fields = {
        layer.GetLayerDefn().GetFieldDefn(index).GetName()
        for index in range(layer.GetLayerDefn().GetFieldCount())
    }
    if attribute not in fields:
        raise ValueError(f"{shape.name} lacks field {attribute}")
    gdal.RasterizeLayer(
        dataset,
        [1],
        layer,
        options=[f"ATTRIBUTE={attribute}", *options],
    )


def _rasterize_burn(dataset, shape: Path, value: int, options=()):
    vector = ogr.Open(str(shape), 0)
    layer = vector.GetLayer(0)
    gdal.RasterizeLayer(
        dataset, [1], layer, burn_values=[value], options=list(options)
    )


def _ids_at_points(shape: Path, points: list[tuple[float, float]]) -> list[set[int]]:
    vector = ogr.Open(str(shape), 0)
    layer = vector.GetLayer(0)
    result = []
    for lon, lat in points:
        layer.SetSpatialFilterRect(lon, lat, lon, lat)
        ids = set()
        point = ogr.Geometry(ogr.wkbPoint)
        point.AddPoint_2D(lon, lat)
        for feature in layer:
            if feature.GetGeometryRef().Intersects(point):
                ids.add(int(feature.GetField("HYBAS_ID")))
        result.append(ids)
    layer.SetSpatialFilter(None)
    return result


def classify_overlap_id_sets(id_sets: list[set[int]]) -> tuple[list[int], list[int]]:
    """Return ambiguous and unmatched indices for raster overlap centres."""
    ambiguous = [index for index, ids in enumerate(id_sets) if len(ids) > 1]
    unmatched = [index for index, ids in enumerate(id_sets) if not ids]
    return ambiguous, unmatched


def resolve_basin_overlaps(
    basin_path: Path,
    coverage_path: Path,
    extracted: Path,
    policy: str,
) -> dict:
    """Distinguish multipart self-overlap from genuinely ambiguous IDs."""
    with rasterio.open(coverage_path) as coverage:
        values = coverage.read(1)
        rows, cols = np.where(values > 1)
        points = [
            coverage.xy(int(row), int(col)) for row, col in zip(rows, cols)
        ]
    all_ids = [set() for _ in points]
    for region in BASIN_REGIONS:
        shape = (
            extracted
            / "hydrobasins"
            / region
            / f"hybas_{region}_lev12_v1c.shp"
        )
        for index, ids in enumerate(_ids_at_points(shape, points)):
            all_ids[index].update(ids)
    ambiguous, unmatched = classify_overlap_id_sets(all_ids)
    if unmatched:
        raise ValueError(
            f"{len(unmatched)} overlap centres did not match any vector feature"
        )
    if policy == "mask_ambiguous" and ambiguous:
        dataset = gdal.Open(str(basin_path), gdal.GA_Update)
        band = dataset.GetRasterBand(1)
        for index in ambiguous:
            band.WriteArray(
                np.zeros((1, 1), dtype=np.uint64),
                int(cols[index]),
                int(rows[index]),
            )
        band.FlushCache()
        dataset = None
    records = [
        {
            "row": int(rows[index]),
            "col": int(cols[index]),
            "lon": float(points[index][0]),
            "lat": float(points[index][1]),
            "candidate_hybas_ids": sorted(all_ids[index]),
            "masked_to_zero": policy == "mask_ambiguous" and index in ambiguous,
        }
        for index in ambiguous
    ]
    return {
        "policy": policy,
        "coverage_gt1_pixels": len(points),
        "single_unique_id_self_overlap_pixels": len(points) - len(ambiguous),
        "ambiguous_multiple_id_pixels": len(ambiguous),
        "ambiguous_masked_to_zero": (
            len(ambiguous) if policy == "mask_ambiguous" else 0
        ),
        "ambiguous_records": records,
    }


def rasterize(
    extracted: Path,
    reference: Path,
    output_dir: Path,
    lake_semantics: str,
    basin_overlap_policy: str,
) -> tuple[Path, Path, Path, dict]:
    if output_dir.exists():
        raise FileExistsError(f"refusing to overwrite {output_dir}")
    temporary = output_dir.with_name(f".{output_dir.name}.tmp-{os.getpid()}")
    if temporary.exists():
        raise FileExistsError(temporary)
    temporary.mkdir(parents=True)
    basin_path = temporary / "hydrobasins_level12_id_30s.tif"
    coverage_path = temporary / "hydrobasins_level12_coverage_count_30s.tif"
    lake_path = temporary / "hydrolakes_id_30s.tif"
    try:
        basin = _create_output(basin_path, reference, gdal.GDT_UInt64, 0)
        coverage = _create_output(coverage_path, reference, gdal.GDT_Byte, 0)
        for region in BASIN_REGIONS:
            shape = (
                extracted
                / "hydrobasins"
                / region
                / f"hybas_{region}_lev12_v1c.shp"
            )
            if not shape.is_file():
                raise FileNotFoundError(shape)
            _rasterize_attribute(basin, shape, "HYBAS_ID")
            _rasterize_burn(coverage, shape, 1, options=("MERGE_ALG=ADD",))
        basin.FlushCache()
        coverage.FlushCache()
        basin = coverage = None

        lake_shape = extracted / "hydrolakes" / "HydroLAKES_polys_v10.shp"
        lake = _create_output(lake_path, reference, gdal.GDT_UInt32, 0)
        lake_options = ("ALL_TOUCHED=TRUE",) if lake_semantics == "all_touched" else ()
        _rasterize_attribute(lake, lake_shape, "Hylak_id", lake_options)
        lake.FlushCache()
        lake = None
        overlap_resolution = resolve_basin_overlaps(
            basin_path, coverage_path, extracted, basin_overlap_policy
        )
        temporary.rename(output_dir)
    except Exception:
        # Partial staging remains isolated and is never mistaken for a product.
        raise
    return (
        output_dir / basin_path.name,
        output_dir / coverage_path.name,
        output_dir / lake_path.name,
        overlap_resolution,
    )


def qa_rasters(
    basin_path: Path,
    coverage_path: Path,
    lake_path: Path,
    direction_path: Path,
    domain_path: Path,
) -> dict:
    counts = {
        "pixels": 0,
        "basin_covered": 0,
        "basin_overlap": 0,
        "hydrosheds_land": 0,
        "hydrosheds_land_without_basin": 0,
        "lake_pixels": 0,
        "vic_active_fine_pixels": 0,
        "vic_active_without_basin": 0,
    }
    with netCDF4.Dataset(domain_path) as domain:
        active_south = np.ma.filled(domain["mask"][:], 0).astype(bool)
    with rasterio.open(basin_path) as basins, rasterio.open(
        coverage_path
    ) as coverage, rasterio.open(lake_path) as lakes, rasterio.open(
        direction_path
    ) as direction:
        if not (
            basins.shape
            == coverage.shape
            == lakes.shape
            == direction.shape
        ):
            raise ValueError("output/reference shapes differ")
        edge = {"west_covered": 0, "east_covered": 0, "west_overlap": 0, "east_overlap": 0}
        for _, window in basins.block_windows(1):
            basin = basins.read(1, window=window)
            cover = coverage.read(1, window=window)
            lake = lakes.read(1, window=window)
            flow = direction.read(1, window=window)
            land = flow != direction.nodata
            y0 = int(window.row_off)
            y1 = y0 + int(window.height)
            x0 = int(window.col_off)
            x1 = x0 + int(window.width)
            coarse_north = active_south[::-1]
            fine_active = np.repeat(
                np.repeat(
                    coarse_north[y0 // 10 : (y1 + 9) // 10, x0 // 10 : (x1 + 9) // 10],
                    10,
                    axis=0,
                ),
                10,
                axis=1,
            )
            fine_active = fine_active[y0 % 10 : y0 % 10 + basin.shape[0], x0 % 10 : x0 % 10 + basin.shape[1]]
            counts["pixels"] += basin.size
            counts["basin_covered"] += int((basin > 0).sum())
            counts["basin_overlap"] += int((cover > 1).sum())
            counts["hydrosheds_land"] += int(land.sum())
            counts["hydrosheds_land_without_basin"] += int((land & (basin == 0)).sum())
            counts["lake_pixels"] += int((lake > 0).sum())
            counts["vic_active_fine_pixels"] += int(fine_active.sum())
            counts["vic_active_without_basin"] += int((fine_active & (basin == 0)).sum())
            if x0 == 0:
                edge["west_covered"] += int((basin[:, 0] > 0).sum())
                edge["west_overlap"] += int((cover[:, 0] > 1).sum())
            if x1 == basins.width:
                edge["east_covered"] += int((basin[:, -1] > 0).sum())
                edge["east_overlap"] += int((cover[:, -1] > 1).sum())
    return {"counts": counts, "dateline_edge_columns": edge}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--extracted", type=Path, required=True)
    parser.add_argument("--direction", type=Path, required=True)
    parser.add_argument("--accumulation", type=Path, required=True)
    parser.add_argument("--domain", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument(
        "--lake-semantics", choices=("center", "all_touched"), required=True
    )
    parser.add_argument(
        "--basin-overlap-policy",
        choices=("fail", "mask_ambiguous"),
        required=True,
    )
    args = parser.parse_args()
    contract = assert_reference_contract(args.direction, args.accumulation)
    basin, coverage, lake, overlap_resolution = rasterize(
        args.extracted,
        args.direction,
        args.output_dir,
        args.lake_semantics,
        args.basin_overlap_policy,
    )
    report = {
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "grid_contract": contract,
        "lake_rasterization_semantics": args.lake_semantics,
        "basin_overlap_resolution": overlap_resolution,
        "outputs": [str(basin), str(coverage), str(lake)],
        "qa": qa_rasters(basin, coverage, lake, args.direction, args.domain),
    }
    write_json_new(args.manifest, report)
    if (
        args.basin_overlap_policy == "fail"
        and overlap_resolution["ambiguous_multiple_id_pixels"] > 0
    ):
        raise ValueError(
            "ambiguous HydroBASINS IDs found; failed manifest was written"
        )


if __name__ == "__main__":
    main()
