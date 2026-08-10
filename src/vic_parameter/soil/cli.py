"""Command-line tools for read-only soil audit and semantic checks."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

import numpy as np
import xarray as xr

from .baseflow import (
    attach_nijssen_baseflow_nearest,
    read_image_global_baseflow,
    validate_baseflow_semantics,
)
from .assembly import assemble_image_soil_candidate
from .effective_depth import attach_nijssen_effective_depth, audit_nijssen_effective_depth
from .final_fallback import apply_historical_and_band_defaults
from .canonical_mask import apply_canonical_mask, audit_canonical_mask
from .fao_wise import audit_prior_tile, build_prior_tile, extract_required_surfaces
from .inventory import inventory_paths
from .soilgrids_tiles import audit_5min_tile, build_5min_tile
from .route_compare import compare_tiles
from .ptf_factorial import build_lookup_5min_tile, compare_ptfs
from .gapfill import audit_gapfill, fill_soilgrids_from_fao_wise
from .soilgrids_catalog import rewrite_master_vrt_for_remote_tiles
from .production_tiles import active_tile_manifest, authorize_candidate_manifest
from .legacy_nijssen import (
    audit_layer_construction,
    compare_parameter_tables,
    read_compact_rows,
    read_rows,
)
from vic_parameter.netcdf import write_netcdf_atomic


def _write_json_no_overwrite(payload: object, destination: Path | None) -> None:
    text = json.dumps(payload, indent=2, sort_keys=True) + "\n"
    if destination is None:
        sys.stdout.write(text)
        return
    destination = destination.resolve()
    if destination.exists():
        raise FileExistsError(f"Refusing to overwrite existing report: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".partial")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(destination)


def _inventory(args: argparse.Namespace) -> int:
    _write_json_no_overwrite(
        {"schema_version": 1, "files": inventory_paths(args.paths)},
        args.output,
    )
    return 0


def _check_baseflow(args: argparse.Namespace) -> int:
    option = read_image_global_baseflow(args.global_parameter)
    with xr.open_dataset(args.soil_netcdf, engine="netcdf4", mask_and_scale=True) as dataset:
        if "lat" in dataset.dims:
            audits = [
                validate_baseflow_semantics(
                    dataset.isel(lat=slice(start, start + args.lat_chunk_rows)), option
                )
                for start in range(0, dataset.sizes["lat"], args.lat_chunk_rows)
            ]
            errors = tuple(dict.fromkeys(error for audit in audits for error in audit.errors))
            valid_cell_count = sum(audit.valid_cell_count for audit in audits)
            semantics = audits[0].semantics
            ok = not errors
        else:
            audit = validate_baseflow_semantics(dataset, option)
            errors = audit.errors
            valid_cell_count = audit.valid_cell_count
            semantics = audit.semantics
            ok = audit.ok
    payload = {
        "schema_version": 1,
        "global_parameter": str(args.global_parameter.resolve()),
        "soil_netcdf": str(args.soil_netcdf.resolve()),
        "configured_option": option.value,
        "declared_semantics": semantics,
        "valid_cell_count": valid_cell_count,
        "ok": ok,
        "errors": list(errors),
    }
    _write_json_no_overwrite(payload, args.output)
    return 0 if ok else 2


def _audit_historical(args: argparse.Namespace) -> int:
    rows = read_rows(args.soil_table, args.compact_header)
    payload = {"schema_version": 1, **audit_layer_construction(rows)}
    payload["soil_table"] = str(args.soil_table.resolve())
    payload["compact_header"] = str(args.compact_header.resolve())
    _write_json_no_overwrite(payload, args.output)
    return 0


def _compare_historical(args: argparse.Namespace) -> int:
    before = read_compact_rows(args.before, args.compact_header)
    after = read_compact_rows(args.after, args.compact_header)
    payload = {
        "schema_version": 1,
        "before": str(args.before.resolve()),
        "after": str(args.after.resolve()),
        "compact_header": str(args.compact_header.resolve()),
        **compare_parameter_tables(
            before,
            after,
            absolute_tolerance=args.absolute_tolerance,
            relative_tolerance=args.relative_tolerance,
        ),
    }
    _write_json_no_overwrite(payload, args.output)
    return 0


def _build_fao_wise_tile(args: argparse.Namespace) -> int:
    with xr.open_dataset(args.domain, engine="netcdf4") as domain:
        tile = build_prior_tile(
            args.archive,
            domain,
            output_rows=slice(args.row_start, args.row_stop),
            output_columns=slice(args.column_start, args.column_stop),
        )
        write_netcdf_atomic(tile, args.output)
    return 0


def _qa_fao_wise_tile(args: argparse.Namespace) -> int:
    with xr.open_dataset(args.tile, engine="netcdf4") as dataset:
        payload = audit_prior_tile(dataset)
    payload["tile"] = str(args.tile.resolve())
    _write_json_no_overwrite(payload, args.output)
    return 0 if payload["structural_ok"] else 2


def _extract_fao_wise(args: argparse.Namespace) -> int:
    extract_required_surfaces(args.archive, args.destination, args.manifest)
    return 0


def _build_soilgrids_tile(args: argparse.Namespace) -> int:
    tile = build_5min_tile(args.predictor_directory)
    write_netcdf_atomic(tile, args.output)
    return 0


def _qa_soilgrids_tile(args: argparse.Namespace) -> int:
    with xr.open_dataset(args.tile, engine="netcdf4") as dataset:
        active_mask = None
        if args.domain is not None:
            bounds = (args.row_start, args.row_stop, args.column_start, args.column_stop)
            if any(value is None for value in bounds):
                raise ValueError("Domain QA requires all row/column slice bounds")
            with xr.open_dataset(args.domain, engine="netcdf4") as domain:
                subset = domain.isel(
                    lat=slice(args.row_start, args.row_stop),
                    lon=slice(args.column_start, args.column_stop),
                )
                if not np.allclose(subset.lat, dataset.lat) or not np.allclose(
                    subset.lon, dataset.lon
                ):
                    raise ValueError("Domain slice coordinates do not match soil tile")
                active_mask = np.asarray(subset["mask"]) > 0
        payload = audit_5min_tile(dataset, active_mask=active_mask)
    payload["tile"] = str(args.tile.resolve())
    _write_json_no_overwrite(payload, args.output)
    return 0 if payload["scientific_ok"] else 2


def _build_effective_depth(args: argparse.Namespace) -> int:
    rows = read_rows(args.soil_table, args.compact_header)
    with xr.open_dataset(args.tile, engine="netcdf4") as tile:
        output = attach_nijssen_effective_depth(
            tile.load(),
            rows,
            maximum_nearest_distance_km=args.maximum_nearest_distance_km,
            prior_layer_1_m=args.prior_layer_1_m,
            prior_layer_2_m=args.prior_layer_2_m,
        )
    output.attrs["soil_depth_historical_table"] = str(args.soil_table.resolve())
    write_netcdf_atomic(output, args.output)
    return 0


def _qa_effective_depth(args: argparse.Namespace) -> int:
    with xr.open_dataset(args.tile, engine="netcdf4") as tile:
        payload = audit_nijssen_effective_depth(tile)
    payload["tile"] = str(args.tile.resolve())
    _write_json_no_overwrite(payload, args.output)
    return 0 if payload["ok"] else 2


def _build_baseflow_mapping(args: argparse.Namespace) -> int:
    rows = read_rows(args.soil_table, args.compact_header)
    with xr.open_dataset(args.tile, engine="netcdf4") as tile:
        output = attach_nijssen_baseflow_nearest(tile.load(), rows)
    output.attrs["baseflow_historical_table"] = str(args.soil_table.resolve())
    write_netcdf_atomic(output, args.output)
    return 0


def _build_depth_baseflow(args: argparse.Namespace) -> int:
    rows = read_rows(args.soil_table, args.compact_header)
    with xr.open_dataset(args.tile, engine="netcdf4") as tile_source:
        output = attach_nijssen_effective_depth(
            tile_source.load(),
            rows,
            maximum_nearest_distance_km=args.maximum_nearest_distance_km,
            prior_layer_1_m=args.prior_layer_1_m,
            prior_layer_2_m=args.prior_layer_2_m,
        )
    output = attach_nijssen_baseflow_nearest(output, rows)
    output.attrs.update(
        {
            "soil_depth_historical_table": str(args.soil_table.resolve()),
            "baseflow_historical_table": str(args.soil_table.resolve()),
        }
    )
    write_netcdf_atomic(output, args.output)
    return 0


def _assemble_soil_candidate(args: argparse.Namespace) -> int:
    with xr.open_dataset(args.tile, engine="netcdf4") as tile_source:
        tile = tile_source.load()
    with xr.open_dataset(args.template, engine="netcdf4") as template_source:
        template = template_source.sel(
            lat=tile.lat, lon=tile.lon, method="nearest", tolerance=1e-8
        ).load()
        template = template.assign_coords(lat=tile.lat, lon=tile.lon)
    output = assemble_image_soil_candidate(tile, template)
    output.attrs["explicit_template_file"] = str(args.template.resolve())
    write_netcdf_atomic(output, args.output)
    return 0


def _compare_soil_routes(args: argparse.Namespace) -> int:
    with xr.open_dataset(args.fao_wise_tile, engine="netcdf4") as fao_wise:
        with xr.open_dataset(args.soilgrids_tile, engine="netcdf4") as soilgrids:
            payload = compare_tiles(fao_wise, soilgrids)
    payload["fao_wise_tile"] = str(args.fao_wise_tile.resolve())
    payload["soilgrids_tile"] = str(args.soilgrids_tile.resolve())
    _write_json_no_overwrite(payload, args.output)
    return 0


def _build_soilgrids_lookup_tile(args: argparse.Namespace) -> int:
    tile = build_lookup_5min_tile(args.predictor_directory)
    write_netcdf_atomic(tile, args.output)
    return 0


def _compare_ptfs(args: argparse.Namespace) -> int:
    with xr.open_dataset(args.continuous_tile, engine="netcdf4") as continuous:
        with xr.open_dataset(args.lookup_tile, engine="netcdf4") as lookup:
            payload = compare_ptfs(continuous, lookup)
    payload["continuous_tile"] = str(args.continuous_tile.resolve())
    payload["lookup_tile"] = str(args.lookup_tile.resolve())
    _write_json_no_overwrite(payload, args.output)
    return 0


def _build_gapfill_pilot(args: argparse.Namespace) -> int:
    with xr.open_dataset(args.soilgrids_tile, engine="netcdf4") as soilgrids:
        paths = [args.fao_wise_tile, *args.fao_wise_neighbor]
        opened = [xr.open_dataset(path, engine="netcdf4") for path in paths]
        try:
            target_center = float(soilgrids.lon.mean())
            aligned_longitudes = []
            for dataset in opened:
                source_center = float(dataset.lon.mean())
                shift = 360.0 * round((target_center - source_center) / 360.0)
                aligned_longitudes.append(dataset.assign_coords(lon=dataset.lon + shift))
            fao_wise = xr.combine_by_coords(
                aligned_longitudes, combine_attrs="drop_conflicts"
            ).load()
            output = fill_soilgrids_from_fao_wise(
                soilgrids,
                fao_wise,
                maximum_nearest_distance_degrees=args.maximum_nearest_distance_degrees,
            )
            write_netcdf_atomic(output, args.output)
        finally:
            for dataset in opened:
                dataset.close()
    return 0


def _qa_gapfill_pilot(args: argparse.Namespace) -> int:
    with xr.open_dataset(args.tile, engine="netcdf4") as dataset:
        payload = audit_gapfill(dataset)
    payload["tile"] = str(args.tile.resolve())
    _write_json_no_overwrite(payload, args.output)
    return 0 if payload["complete_for_active_tile"] else 2


def _apply_final_fallback(args: argparse.Namespace) -> int:
    rows = read_rows(args.soil_table, args.compact_header)
    defaults = json.loads(args.defaults.read_text())
    with xr.open_dataset(args.tile, engine="netcdf4") as dataset:
        output = apply_historical_and_band_defaults(dataset.load(), rows, defaults)
    output.attrs["final_default_manifest"] = str(args.defaults.resolve())
    write_netcdf_atomic(output, args.output)
    return 0


def _apply_canonical_mask(args: argparse.Namespace) -> int:
    with xr.open_dataset(args.tile, engine="netcdf4") as tile_source, xr.open_dataset(args.domain, engine="netcdf4") as domain:
        tile = tile_source.load()
        mask = domain["mask"].sel(
            lat=tile.lat, lon=tile.lon, method="nearest", tolerance=1e-6
        ).load() > 0
        mask = mask.assign_coords(lat=tile.lat, lon=tile.lon)
    output = apply_canonical_mask(tile, mask)
    output.attrs["canonical_domain"] = str(args.domain.resolve())
    write_netcdf_atomic(output, args.output)
    return 0


def _qa_canonical_mask(args: argparse.Namespace) -> int:
    with xr.open_dataset(args.tile, engine="netcdf4") as tile, xr.open_dataset(args.domain, engine="netcdf4") as domain:
        mask = domain["mask"].sel(
            lat=tile.lat, lon=tile.lon, method="nearest", tolerance=1e-6
        ).load() > 0
        mask = mask.assign_coords(lat=tile.lat, lon=tile.lon)
        payload = audit_canonical_mask(tile, mask)
    payload["tile"] = str(args.tile.resolve())
    payload["domain"] = str(args.domain.resolve())
    _write_json_no_overwrite(payload, args.output)
    return 0 if payload["ok"] else 2


def _rewrite_soilgrids_vrt(args: argparse.Namespace) -> int:
    rewrite_master_vrt_for_remote_tiles(args.source, args.destination, args.property)
    return 0


def _build_active_tile_manifest(args: argparse.Namespace) -> int:
    with xr.open_dataset(args.domain, engine="netcdf4") as domain:
        payload = active_tile_manifest(domain, tile_degrees=args.tile_degrees)
    payload["domain"] = str(args.domain.resolve())
    _write_json_no_overwrite(payload, args.output)
    return 0


def _authorize_candidate_manifest(args: argparse.Namespace) -> int:
    payload = authorize_candidate_manifest(args.source)
    _write_json_no_overwrite(payload, args.output)
    return 0


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="vic-soil")
    subparsers = root.add_subparsers(dest="command", required=True)

    inventory = subparsers.add_parser("inventory", help="checksum read-only inputs")
    inventory.add_argument("paths", nargs="+", type=Path)
    inventory.add_argument("--output", type=Path)
    inventory.set_defaults(func=_inventory)

    baseflow = subparsers.add_parser(
        "check-baseflow", help="validate image-driver baseflow semantics"
    )
    baseflow.add_argument("global_parameter", type=Path)
    baseflow.add_argument("soil_netcdf", type=Path)
    baseflow.add_argument("--output", type=Path)
    baseflow.add_argument("--lat-chunk-rows", type=int, default=120)
    baseflow.set_defaults(func=_check_baseflow)

    historical = subparsers.add_parser(
        "audit-historical", help="audit historical three-layer construction"
    )
    historical.add_argument("soil_table", type=Path)
    historical.add_argument("compact_header", type=Path)
    historical.add_argument("--output", type=Path)
    historical.set_defaults(func=_audit_historical)

    comparison = subparsers.add_parser(
        "compare-historical", help="compare aligned historical parameter tables"
    )
    comparison.add_argument("before", type=Path)
    comparison.add_argument("after", type=Path)
    comparison.add_argument("compact_header", type=Path)
    comparison.add_argument("--output", type=Path)
    comparison.add_argument("--absolute-tolerance", type=float, default=0.0051)
    comparison.add_argument("--relative-tolerance", type=float, default=1e-6)
    comparison.set_defaults(func=_compare_historical)

    fao_tile = subparsers.add_parser(
        "build-fao-wise-tile", help="build a prior-only FAO/WISE intermediate tile"
    )
    fao_tile.add_argument("archive", type=Path)
    fao_tile.add_argument("domain", type=Path)
    fao_tile.add_argument("output", type=Path)
    fao_tile.add_argument("--row-start", type=int, required=True)
    fao_tile.add_argument("--row-stop", type=int, required=True)
    fao_tile.add_argument("--column-start", type=int, required=True)
    fao_tile.add_argument("--column-stop", type=int, required=True)
    fao_tile.set_defaults(func=_build_fao_wise_tile)

    fao_qa = subparsers.add_parser(
        "qa-fao-wise-tile", help="audit a prior-only FAO/WISE intermediate tile"
    )
    fao_qa.add_argument("tile", type=Path)
    fao_qa.add_argument("--output", type=Path, required=True)
    fao_qa.set_defaults(func=_qa_fao_wise_tile)

    extraction = subparsers.add_parser(
        "extract-fao-wise-surfaces", help="atomically extract required archived surfaces"
    )
    extraction.add_argument("archive", type=Path)
    extraction.add_argument("destination", type=Path)
    extraction.add_argument("--manifest", type=Path, required=True)
    extraction.set_defaults(func=_extract_fao_wise)

    soilgrids_tile = subparsers.add_parser(
        "build-soilgrids-tile", help="build a SoilGrids-Cosby 5-minute intermediate tile"
    )
    soilgrids_tile.add_argument("predictor_directory", type=Path)
    soilgrids_tile.add_argument("output", type=Path)
    soilgrids_tile.set_defaults(func=_build_soilgrids_tile)

    soilgrids_qa = subparsers.add_parser(
        "qa-soilgrids-tile", help="audit a SoilGrids-Cosby intermediate tile"
    )
    soilgrids_qa.add_argument("tile", type=Path)
    soilgrids_qa.add_argument("--output", type=Path, required=True)
    soilgrids_qa.add_argument("--domain", type=Path)
    soilgrids_qa.add_argument("--row-start", type=int)
    soilgrids_qa.add_argument("--row-stop", type=int)
    soilgrids_qa.add_argument("--column-start", type=int)
    soilgrids_qa.add_argument("--column-stop", type=int)
    soilgrids_qa.set_defaults(func=_qa_soilgrids_tile)

    effective_depth = subparsers.add_parser(
        "build-effective-depth",
        help="attach non-observational Nijssen effective depth to a soil tile",
    )
    effective_depth.add_argument("tile", type=Path)
    effective_depth.add_argument("soil_table", type=Path)
    effective_depth.add_argument("compact_header", type=Path)
    effective_depth.add_argument("output", type=Path)
    effective_depth.add_argument("--maximum-nearest-distance-km", type=float, default=150.0)
    effective_depth.add_argument("--prior-layer-1-m", type=float, default=0.3)
    effective_depth.add_argument("--prior-layer-2-m", type=float, default=0.7)
    effective_depth.set_defaults(func=_build_effective_depth)

    effective_depth_qa = subparsers.add_parser(
        "qa-effective-depth", help="audit effective-depth semantics and 100-mm closure"
    )
    effective_depth_qa.add_argument("tile", type=Path)
    effective_depth_qa.add_argument("--output", type=Path, required=True)
    effective_depth_qa.set_defaults(func=_qa_effective_depth)

    baseflow_mapping = subparsers.add_parser(
        "build-baseflow-mapping",
        help="attach historical NIJSSEN2001 baseflow by direct nearest resampling",
    )
    baseflow_mapping.add_argument("tile", type=Path)
    baseflow_mapping.add_argument("soil_table", type=Path)
    baseflow_mapping.add_argument("compact_header", type=Path)
    baseflow_mapping.add_argument("output", type=Path)
    baseflow_mapping.set_defaults(func=_build_baseflow_mapping)

    depth_baseflow = subparsers.add_parser(
        "build-depth-baseflow",
        help="attach effective depth and NIJSSEN2001 baseflow to a gap-filled tile",
    )
    depth_baseflow.add_argument("tile", type=Path)
    depth_baseflow.add_argument("soil_table", type=Path)
    depth_baseflow.add_argument("compact_header", type=Path)
    depth_baseflow.add_argument("output", type=Path)
    depth_baseflow.add_argument("--maximum-nearest-distance-km", type=float, default=150.0)
    depth_baseflow.add_argument("--prior-layer-1-m", type=float, default=0.3)
    depth_baseflow.add_argument("--prior-layer-2-m", type=float, default=0.7)
    depth_baseflow.set_defaults(func=_build_depth_baseflow)

    assembly = subparsers.add_parser(
        "assemble-soil-candidate",
        help="assemble a representative image-driver soil candidate with an explicit template",
    )
    assembly.add_argument("tile", type=Path)
    assembly.add_argument("template", type=Path)
    assembly.add_argument("output", type=Path)
    assembly.set_defaults(func=_assemble_soil_candidate)

    route_comparison = subparsers.add_parser(
        "compare-soil-routes", help="compare aligned FAO/WISE and SoilGrids tiles"
    )
    route_comparison.add_argument("fao_wise_tile", type=Path)
    route_comparison.add_argument("soilgrids_tile", type=Path)
    route_comparison.add_argument("--output", type=Path, required=True)
    route_comparison.set_defaults(func=_compare_soil_routes)

    lookup_tile = subparsers.add_parser(
        "build-soilgrids-lookup-tile",
        help="build a SoilGrids tile with the archived 11-class lookup",
    )
    lookup_tile.add_argument("predictor_directory", type=Path)
    lookup_tile.add_argument("output", type=Path)
    lookup_tile.set_defaults(func=_build_soilgrids_lookup_tile)

    ptf_comparison = subparsers.add_parser(
        "compare-soilgrids-ptfs", help="compare continuous and 11-class PTF tiles"
    )
    ptf_comparison.add_argument("continuous_tile", type=Path)
    ptf_comparison.add_argument("lookup_tile", type=Path)
    ptf_comparison.add_argument("--output", type=Path, required=True)
    ptf_comparison.set_defaults(func=_compare_ptfs)

    gapfill = subparsers.add_parser(
        "build-soilgrids-gapfill-pilot",
        help="fill SoilGrids gaps from FAO/WISE texture with source flags",
    )
    gapfill.add_argument("soilgrids_tile", type=Path)
    gapfill.add_argument("fao_wise_tile", type=Path)
    gapfill.add_argument("output", type=Path)
    gapfill.add_argument("--fao-wise-neighbor", type=Path, action="append", default=[])
    gapfill.add_argument("--maximum-nearest-distance-degrees", type=float, default=0.0)
    gapfill.set_defaults(func=_build_gapfill_pilot)

    gapfill_qa = subparsers.add_parser(
        "qa-soilgrids-gapfill-pilot", help="audit an explicit-source gap-fill pilot"
    )
    gapfill_qa.add_argument("tile", type=Path)
    gapfill_qa.add_argument("--output", type=Path, required=True)
    gapfill_qa.set_defaults(func=_qa_gapfill_pilot)

    final_fallback = subparsers.add_parser(
        "apply-final-fallback", help="resolve remaining gaps without MPR inputs"
    )
    final_fallback.add_argument("tile", type=Path)
    final_fallback.add_argument("soil_table", type=Path)
    final_fallback.add_argument("compact_header", type=Path)
    final_fallback.add_argument("defaults", type=Path)
    final_fallback.add_argument("output", type=Path)
    final_fallback.set_defaults(func=_apply_final_fallback)

    canonical_mask = subparsers.add_parser(
        "apply-canonical-mask", help="strictly mask a soil tile to the canonical VIC domain"
    )
    canonical_mask.add_argument("tile", type=Path)
    canonical_mask.add_argument("domain", type=Path)
    canonical_mask.add_argument("output", type=Path)
    canonical_mask.set_defaults(func=_apply_canonical_mask)

    canonical_mask_qa = subparsers.add_parser(
        "qa-canonical-mask", help="audit soil tile identity with the canonical VIC domain mask"
    )
    canonical_mask_qa.add_argument("tile", type=Path)
    canonical_mask_qa.add_argument("domain", type=Path)
    canonical_mask_qa.add_argument("--output", type=Path, required=True)
    canonical_mask_qa.set_defaults(func=_qa_canonical_mask)

    vrt_rewrite = subparsers.add_parser(
        "rewrite-soilgrids-vrt",
        help="rewrite a snapshotted master VRT to absolute remote tile paths",
    )
    vrt_rewrite.add_argument("source", type=Path)
    vrt_rewrite.add_argument("destination", type=Path)
    vrt_rewrite.add_argument("--property", required=True)
    vrt_rewrite.set_defaults(func=_rewrite_soilgrids_vrt)

    tile_manifest = subparsers.add_parser(
        "build-active-tile-manifest", help="build a dry-run active production tile list"
    )
    tile_manifest.add_argument("domain", type=Path)
    tile_manifest.add_argument("--tile-degrees", type=float, default=10.0)
    tile_manifest.add_argument("--output", type=Path, required=True)
    tile_manifest.set_defaults(func=_build_active_tile_manifest)

    authorization = subparsers.add_parser(
        "authorize-candidate-manifest",
        help="promote a checked dry run to candidate intermediate production",
    )
    authorization.add_argument("source", type=Path)
    authorization.add_argument("--output", type=Path, required=True)
    authorization.set_defaults(func=_authorize_candidate_manifest)
    return root


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
