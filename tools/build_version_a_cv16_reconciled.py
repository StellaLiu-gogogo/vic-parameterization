#!/usr/bin/env python3
"""Build domain-complete annual Version-A Cv16 products without changing old inputs."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

import netCDF4
import numpy as np

from vic_parameter.human_impact.domain_reconciliation import (
    compose_gap_cells,
    nearest_composition,
    normalize_composition,
)
from vic_parameter.human_impact.reconcile import interpolate_snapshots

SNAPSHOT_YEARS = (2000, 2005, 2010, 2015, 2020)
CLASS_NAMES = (
    "evergreen_needleleaf", "evergreen_broadleaf", "deciduous_needleleaf",
    "deciduous_broadleaf", "mixed_forest", "closed_shrubland", "open_shrubland",
    "woody_savanna", "savanna", "grassland", "permanent_wetland", "rainfed_crop",
    "urban", "irrigated_non_paddy_crop", "irrigated_paddy_crop", "barren",
)


def natural_vic14(cv: np.ndarray) -> np.ndarray:
    return np.concatenate((cv[:11], cv[12:14]), axis=0)


def management_composition(year: int, root: Path) -> np.ndarray:
    snapshots = {name: {} for name in ("rf", "nonpaddy", "paddy")}
    for snapshot_year in SNAPSHOT_YEARS:
        split_path = root / "crop_split_ratios_v2" / f"MIRCA-OS_v2_crop_split_ratios_{snapshot_year}_5min_domain_nogl.nc"
        ratio_path = root / "management_ratios_v2" / f"MIRCA-OS_management_ratios_{snapshot_year}_5min_domain_nogl.nc"
        with netCDF4.Dataset(split_path) as source:
            paddy = np.asarray(source["constrained_paddy_ha"][:], dtype=np.float32)
        with netCDF4.Dataset(ratio_path) as source:
            irrigated = np.asarray(source["mirca_max_ir_ha"][:], dtype=np.float32)
            rainfed = np.asarray(source["mirca_max_rf_ha"][:], dtype=np.float32)
        snapshots["rf"][snapshot_year] = rainfed
        snapshots["nonpaddy"][snapshot_year] = np.maximum(irrigated - paddy, 0)
        snapshots["paddy"][snapshot_year] = paddy
    components = [interpolate_snapshots(year, snapshots[name], SNAPSHOT_YEARS)[0] for name in snapshots]
    composition, _ = normalize_composition(np.stack(components).astype(np.float32))
    return composition


def write_output(path: Path, year: int, lat: np.ndarray, lon: np.ndarray, cv: np.ndarray,
                 active: np.ndarray, provenance: np.ndarray, distance: np.ndarray,
                 candidate: Path, split: Path) -> None:
    partial = path.with_suffix(path.suffix + ".partial")
    path.parent.mkdir(parents=True, exist_ok=True)
    compression = {"zlib": True, "complevel": 4, "shuffle": True, "fletcher32": True}
    try:
        with netCDF4.Dataset(partial, "w", format="NETCDF4") as target:
            target.createDimension("veg_class", 16); target.createDimension("lat", lat.size); target.createDimension("lon", lon.size)
            classes = target.createVariable("veg_class", "i2", ("veg_class",)); classes[:] = np.arange(1, 17); classes.class_names = "|".join(CLASS_NAMES)
            target.createVariable("lat", "f8", ("lat",))[:] = lat; target.createVariable("lon", "f8", ("lon",))[:] = lon
            target.createVariable("Cv", "f4", ("veg_class", "lat", "lon"), fill_value=np.nan, **compression)[:] = np.where(active[None], cv, np.nan)
            nveg = np.sum(cv[:15] > 0, axis=0).astype(np.int16)
            target.createVariable("Nveg", "i2", ("lat", "lon"), fill_value=-1, **compression)[:] = np.where(active, nveg, -1)
            flag = target.createVariable("domain_reconciliation_flag", "u1", ("lat", "lon"), fill_value=np.uint8(255), **compression)
            flag[:] = np.where(active, provenance, 255); flag.flag_values = np.array([0, 1, 2, 3], dtype="u1")
            flag.flag_meanings = "original_terrestrial same_cell_multiyear_natural nearest_natural_le_500km nearest_natural_gt_500km"
            target.createVariable("natural_donor_distance_km", "f4", ("lat", "lon"), fill_value=np.nan, **compression)[:] = np.where(provenance >= 2, distance, np.nan)
            target.title = "Human-impact Version A domain-reconciled dynamic Cv16"
            target.reconciliation_contract = "remove MODIS open water and normalize terrestrial support; fill zero-support canonical cells with same-cell multiyear or fixed nearest 2003-2022 climatological natural composition; preserve evidence-based dynamic crop"
            target.class_contract = "1-11 natural; 12 rainfed; 13 urban; 14 irrigated non-paddy; 15 irrigated paddy; 16 barren"
            target.year = year; target.candidate_source = str(candidate.resolve()); target.crop_split_source = str(split.resolve())
        os.replace(partial, path)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--domain", type=Path, required=True)
    parser.add_argument("--candidate-pattern", required=True)
    parser.add_argument("--split-pattern", required=True)
    parser.add_argument("--mirca-root", type=Path, required=True)
    parser.add_argument("--output-pattern", required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args()
    years = list(range(2003, 2023))
    outputs = [Path(args.output_pattern.format(year=year)) for year in years]
    if args.manifest.exists() or any(path.exists() for path in outputs):
        raise FileExistsError("refusing to overwrite reconciled Cv16 products")
    with netCDF4.Dataset(args.domain) as source:
        active = np.ma.filled(source["mask"][:], 0) > 0
        lat = np.asarray(source["lat"][:]); lon = np.asarray(source["lon"][:])
    climate_sum = np.zeros((13,) + active.shape, dtype=np.float32)
    climate_count = np.zeros(active.shape, dtype=np.uint8)
    for year in years:
        with netCDF4.Dataset(Path(args.candidate_pattern.format(year=year))) as source:
            natural = natural_vic14(np.ma.filled(source["Cv"][:], 0).astype(np.float32))
        normalized, support = normalize_composition(natural)
        climate_sum += normalized
        climate_count += support
    climate = np.zeros_like(climate_sum)
    np.divide(climate_sum, climate_count, out=climate, where=climate_count > 0)
    persistent_gap = active & (climate_count == 0)
    climate_donors = active & (climate_count > 0)
    persistent_natural, persistent_distance = nearest_composition(
        climate, climate_donors, persistent_gap, lat, lon,
    )
    persistent_y, persistent_x = np.nonzero(persistent_gap)
    persistent_lookup = np.full(active.shape, -1, dtype=np.int32)
    persistent_lookup[persistent_y, persistent_x] = np.arange(persistent_y.size)

    reports = []
    for year, output in zip(years, outputs, strict=True):
        candidate_path = Path(args.candidate_pattern.format(year=year))
        split_path = Path(args.split_pattern.format(year=year))
        with netCDF4.Dataset(candidate_path) as source:
            old = np.ma.filled(source["Cv"][:], 0).astype(np.float32)
            requested = np.ma.filled(source["requested_crop_fraction"][:], 0).astype(np.float32)
        with netCDF4.Dataset(split_path) as source:
            crop = np.ma.filled(source["crop_fraction"][:], 0).astype(np.float32)
        cv = np.zeros((16,) + active.shape, dtype=np.float32)
        cv[:11] = old[:11]; cv[11] = crop[0]; cv[12] = old[12]
        cv[13] = crop[1]; cv[14] = crop[2]; cv[15] = old[13]
        original = active & (old.sum(axis=0, dtype=np.float64) > 0)
        gap = active & ~original
        same_cell = gap & (climate_count > 0)
        nearest = gap & ~same_cell
        provenance = np.zeros(active.shape, dtype=np.uint8)
        provenance[same_cell] = 1
        distance = np.full(active.shape, np.nan, dtype=np.float32)
        natural_fill = np.zeros((13, int(gap.sum())), dtype=np.float32)
        gap_y, gap_x = np.nonzero(gap)
        same_positions = same_cell[gap_y, gap_x]
        natural_fill[:, same_positions] = climate[:, gap_y[same_positions], gap_x[same_positions]]
        if nearest.any():
            # These are persistent gaps by construction. Reuse one fixed donor
            # composition so MODIS donor-class noise cannot create land-use jumps.
            nearest_positions = nearest[gap_y, gap_x]
            selected = persistent_lookup[gap_y[nearest_positions], gap_x[nearest_positions]]
            if np.any(selected < 0):
                raise AssertionError("nearest fallback included a non-persistent gap")
            sampled = persistent_natural[:, selected]
            km = persistent_distance[selected]
            natural_fill[:, nearest_positions] = sampled
            distance[nearest] = km
            provenance[nearest] = np.where(km <= 500.0, 2, 3).astype(np.uint8)
        management = management_composition(year, args.mirca_root)
        gap_crop = management[:, gap_y, gap_x] * np.clip(requested[gap_y, gap_x], 0, 1)
        # MODIS-only crop without MIRCA support remains rainfed by the accepted A1 rule.
        unsupported = (gap_crop.sum(axis=0) == 0) & (requested[gap_y, gap_x] > 0)
        gap_crop[0, unsupported] = requested[gap_y[unsupported], gap_x[unsupported]]
        cv[:, gap_y, gap_x] = compose_gap_cells(natural_fill, gap_crop)
        closure = cv.sum(axis=0, dtype=np.float64)
        if np.any(~np.isfinite(cv[:, active])) or np.any(cv[:, active] < 0):
            raise RuntimeError(f"{year}: non-finite or negative active Cv")
        maximum_error = float(np.max(np.abs(closure[active] - 1.0)))
        if maximum_error > 2e-6 or np.any(np.sum(cv[:, active] > 0, axis=0) == 0):
            raise RuntimeError(f"{year}: domain closure QA failed ({maximum_error})")
        write_output(output, year, lat, lon, cv, active, provenance, distance, candidate_path, split_path)
        reports.append({
            "year": year, "canonical_active_cells": int(active.sum()), "original_cells": int(original.sum()),
            "same_cell_multiyear_cells": int(same_cell.sum()), "nearest_le_500km_cells": int(np.sum(provenance == 2)),
            "nearest_gt_500km_cells": int(np.sum(provenance == 3)), "maximum_donor_distance_km": float(np.nanmax(distance)) if nearest.any() else 0.0,
            "gap_cells_with_crop_evidence": int(np.sum(gap_crop.sum(axis=0) > 0)),
            "maximum_cv_closure_error": maximum_error, "output": str(output.resolve()),
        })
    payload = {"schema_version": 2, "status": "pass", "scientific_definition": "open-water-excluded terrestrial normalization plus same-cell climatology and fixed nearest 2003-2022 climatological natural donor; crop remains dynamic", "years": reports}
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    args.manifest.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
