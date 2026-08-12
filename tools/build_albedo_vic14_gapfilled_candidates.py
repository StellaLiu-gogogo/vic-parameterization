#!/usr/bin/env python3
"""Build MODIS-observed and fixed-barren VIC-14 albedo gap-fill candidates."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
from uuid import uuid4

import netCDF4
import numpy as np
from scipy.spatial import cKDTree

from vic_parameter.modis.albedo_gapfill import (
    choose_dynamic_provenance,
    latitude_band_indices,
    support_weighted_mean,
)


EARTH_RADIUS_KM = 6371.0088
NEIGHBOR_LIMIT_KM = 500.0
LATITUDE_BAND_DEGREES = 5.0
VARIANT_OBSERVED = "modis_observed_barren"
VARIANT_FIXED = "fixed_0p2_barren"


def _read(variable, key) -> np.ndarray:
    return np.ma.asarray(variable[key]).astype("float32").filled(np.nan)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(8 * 1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def _xyz(lon: np.ndarray, lat: np.ndarray) -> np.ndarray:
    lon = np.deg2rad(lon); lat = np.deg2rad(lat); cos_lat = np.cos(lat)
    return np.column_stack((cos_lat * np.cos(lon), cos_lat * np.sin(lon), np.sin(lat)))


def _distance_km(chord: np.ndarray) -> np.ndarray:
    return 2 * EARTH_RADIUS_KM * np.arcsin(np.clip(chord / 2, 0, 1))


def _base(path: Path, lat: np.ndarray, lon: np.ndarray, *, dynamic: bool, variant: str) -> netCDF4.Dataset:
    path.parent.mkdir(parents=True, exist_ok=True)
    root = netCDF4.Dataset(path, "w", format="NETCDF4")
    first = "time" if dynamic else "month"
    root.createDimension(first, 240 if dynamic else 12)
    root.createDimension("veg_class", 14); root.createDimension("lat", len(lat)); root.createDimension("lon", len(lon))
    root.createVariable("lat", "f8", ("lat",))[:] = lat
    root.createVariable("lon", "f8", ("lon",))[:] = lon
    root.createVariable("veg_class", "i2", ("veg_class",))[:] = np.arange(1, 15)
    if dynamic:
        time = root.createVariable("time", "i4", ("time",)); time[:] = np.arange(240)
        time.units = "months since 2003-01-01"; time.calendar = "standard"
    else:
        root.createVariable("month", "i2", ("month",))[:] = np.arange(1, 13)
    dimensions = (first, "veg_class", "lat", "lon")
    kwargs = dict(zlib=True, complevel=4, shuffle=True, fletcher32=True, chunksizes=(1, 1, 120, 240))
    albedo = root.createVariable("albedo", "f4", dimensions, fill_value=np.nan, **kwargs)
    albedo.units = "1"; albedo.valid_min = np.float32(0); albedo.valid_max = np.float32(1)
    support = root.createVariable("source_weighted_subcell_days", "f4", dimensions, fill_value=np.nan, **kwargs)
    support.long_name = "direct support at observation or climatology donor; not pseudo-support"
    provenance = root.createVariable("albedo_provenance", "u1", dimensions, fill_value=np.uint8(255), **kwargs)
    provenance.flag_values = np.arange(8, dtype="u1")
    provenance.flag_meanings = (
        "inactive strict_direct usable_increment same_cell_climatology same_class_month_neighbor_500km "
        "same_class_month_5degree_latitude_band global_same_class_month fixed_barren_0p2"
    )
    root.product_status = "candidate_gapfilled_not_final"
    root.variant = variant
    root.gapfill_order = (
        "strict; usable increment; same-cell class-month climatology; nearest same-class/month climatology <=500 km; "
        "support-weighted same-class/month 5-degree signed-latitude band; support-weighted global same-class/month"
    )
    root.activity_rule = "annual VIC-14 Cv > 0 after locked Cv > 0.001 threshold and normalization"
    root.domain = "VIC global 5 arc-minute no-Greenland"
    return root


def _fill_static(field: np.ndarray, support: np.ndarray, union_active: np.ndarray,
                 lon2d: np.ndarray, lat2d: np.ndarray, lat: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    result = np.full(field.shape, np.nan, dtype="f4")
    result_support = np.full(field.shape, np.nan, dtype="f4")
    source = np.zeros(field.shape, dtype="u1")
    donors = union_active & np.isfinite(field) & np.isfinite(support) & (support > 0)
    result[donors] = field[donors]; result_support[donors] = support[donors]; source[donors] = 1
    missing = union_active & (source == 0)
    if donors.any() and missing.any():
        donor_flat = np.flatnonzero(donors); missing_flat = np.flatnonzero(missing)
        chord, nearest = cKDTree(_xyz(lon2d[donors], lat2d[donors])).query(
            _xyz(lon2d[missing], lat2d[missing]), k=1, workers=-1
        )
        accepted = _distance_km(chord) <= NEIGHBOR_LIMIT_KM
        targets = missing_flat[accepted]; donor_targets = donor_flat[nearest[accepted]]
        result.flat[targets] = field.flat[donor_targets]
        result_support.flat[targets] = support.flat[donor_targets]
        source.flat[targets] = 2
    bands = latitude_band_indices(lat, LATITUDE_BAND_DEGREES)
    for band in np.unique(bands):
        rows = bands == band
        mean, total_support = support_weighted_mean(field[rows], support[rows])
        targets = union_active[rows] & (source[rows] == 0)
        if np.isfinite(mean) and targets.any():
            result[rows] = np.where(targets, mean, result[rows])
            result_support[rows] = np.where(targets, total_support, result_support[rows])
            source[rows] = np.where(targets, 3, source[rows])
    mean, total_support = support_weighted_mean(field, support)
    targets = union_active & (source == 0)
    if np.isfinite(mean):
        result[targets] = mean; result_support[targets] = total_support; source[targets] = 4
    return result, result_support, source


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--direct-dynamic", type=Path, required=True)
    parser.add_argument("--direct-static", type=Path, required=True)
    parser.add_argument("--cv", type=Path, required=True)
    parser.add_argument("--observed-dynamic", type=Path, required=True)
    parser.add_argument("--observed-static", type=Path, required=True)
    parser.add_argument("--fixed-dynamic", type=Path, required=True)
    parser.add_argument("--fixed-static", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    targets = (args.observed_dynamic, args.observed_static, args.fixed_dynamic, args.fixed_static, args.report)
    if any(path.exists() for path in targets):
        raise FileExistsError("refusing to overwrite a candidate output")
    token = uuid4().hex
    temporary = {path: path.with_name(f".{path.name}.{token}.tmp.nc") for path in targets[:-1]}
    roots: list[netCDF4.Dataset] = []
    counts = {VARIANT_OBSERVED: np.zeros(8, dtype="i8"), VARIANT_FIXED: np.zeros(8, dtype="i8")}
    try:
        with netCDF4.Dataset(args.direct_dynamic) as direct_dynamic, netCDF4.Dataset(args.direct_static) as direct_static, netCDF4.Dataset(args.cv) as cv:
            lat = np.asarray(direct_dynamic["lat"][:]); lon = np.asarray(direct_dynamic["lon"][:])
            lon2d, lat2d = np.meshgrid(lon, lat)
            observed_static = _base(temporary[args.observed_static], lat, lon, dynamic=False, variant=VARIANT_OBSERVED)
            fixed_static = _base(temporary[args.fixed_static], lat, lon, dynamic=False, variant=VARIANT_FIXED)
            roots.extend((observed_static, fixed_static))
            union = np.any(np.isfinite(cv["Cv"][:]) & (cv["Cv"][:] > 0), axis=0)
            for month in range(12):
                for klass in range(14):
                    field = _read(direct_static["albedo_wsa_usable"], (month, klass, slice(None), slice(None)))
                    support = _read(direct_static["weighted_subcell_days_usable"], (month, klass, slice(None), slice(None)))
                    filled, filled_support, source = _fill_static(field, support, union[klass], lon2d, lat2d, lat)
                    observed_static["albedo"][month, klass] = filled
                    observed_static["source_weighted_subcell_days"][month, klass] = filled_support
                    observed_static["albedo_provenance"][month, klass] = np.where(union[klass], source, 0)
                    counts[VARIANT_OBSERVED] += np.bincount(source[union[klass]], minlength=8)
                    if klass == 13:
                        fixed_field = np.where(union[klass], 0.2, np.nan).astype("f4")
                        fixed_source = np.where(union[klass], 7, 0).astype("u1")
                        fixed_support = np.full(field.shape, np.nan, dtype="f4")
                    else:
                        fixed_field, fixed_source, fixed_support = filled, source, filled_support
                    fixed_static["albedo"][month, klass] = fixed_field
                    fixed_static["source_weighted_subcell_days"][month, klass] = fixed_support
                    fixed_static["albedo_provenance"][month, klass] = fixed_source
                    counts[VARIANT_FIXED] += np.bincount(fixed_source[union[klass]], minlength=8)
            observed_static.close(); fixed_static.close(); roots.clear()

            observed_dynamic = _base(temporary[args.observed_dynamic], lat, lon, dynamic=True, variant=VARIANT_OBSERVED)
            fixed_dynamic = _base(temporary[args.fixed_dynamic], lat, lon, dynamic=True, variant=VARIANT_FIXED)
            roots.extend((observed_dynamic, fixed_dynamic))
            with netCDF4.Dataset(temporary[args.observed_static]) as filled_static:
                for month in range(12):
                    times = np.arange(month, 240, 12)
                    for klass in range(14):
                        strict = _read(direct_dynamic["albedo_wsa_strict"], (times, klass, slice(None), slice(None)))
                        usable = _read(direct_dynamic["albedo_wsa_usable"], (times, klass, slice(None), slice(None)))
                        strict_support = _read(direct_dynamic["weighted_subcell_days_strict"], (times, klass, slice(None), slice(None)))
                        usable_support = _read(direct_dynamic["weighted_subcell_days_usable"], (times, klass, slice(None), slice(None)))
                        cv_class = _read(cv["Cv"], (slice(None), klass, slice(None), slice(None)))
                        active = np.isfinite(cv_class) & (cv_class > 0)
                        static_field = _read(filled_static["albedo"], (month, klass, slice(None), slice(None)))
                        static_support = _read(filled_static["source_weighted_subcell_days"], (month, klass, slice(None), slice(None)))
                        static_source = np.asarray(filled_static["albedo_provenance"][month, klass], dtype="u1")
                        source3d = np.broadcast_to(static_source, active.shape)
                        provenance = choose_dynamic_provenance(active, strict, usable, source3d)
                        field = np.where(provenance == 1, strict, np.where(provenance == 2, usable, static_field[None]))
                        source_support = np.where(provenance == 1, strict_support,
                                                  np.where(provenance == 2, usable_support, static_support[None]))
                        field = np.where(active, field, np.nan).astype("f4")
                        source_support = np.where(active, source_support, np.nan).astype("f4")
                        for year in range(20):
                            time = int(times[year])
                            observed_dynamic["albedo"][time, klass] = field[year]
                            observed_dynamic["source_weighted_subcell_days"][time, klass] = source_support[year]
                            observed_dynamic["albedo_provenance"][time, klass] = provenance[year]
                        counts[VARIANT_OBSERVED] += np.bincount(provenance[active], minlength=8)
                        if klass == 13:
                            fixed_field = np.where(active, 0.2, np.nan).astype("f4")
                            fixed_provenance = np.where(active, 7, 0).astype("u1")
                            fixed_support = np.full(field.shape, np.nan, dtype="f4")
                        else:
                            fixed_field, fixed_provenance, fixed_support = field, provenance, source_support
                        for year in range(20):
                            time = int(times[year])
                            fixed_dynamic["albedo"][time, klass] = fixed_field[year]
                            fixed_dynamic["source_weighted_subcell_days"][time, klass] = fixed_support[year]
                            fixed_dynamic["albedo_provenance"][time, klass] = fixed_provenance[year]
                        counts[VARIANT_FIXED] += np.bincount(fixed_provenance[active], minlength=8)
                    observed_dynamic.sync(); fixed_dynamic.sync()
            observed_dynamic.close(); fixed_dynamic.close(); roots.clear()
        for final, temp in temporary.items():
            os.replace(temp, final)
        payload = {
            "schema_version": 1,
            "status": "candidate_gapfilled_scientific_acceptance_pending",
            "neighbor_limit_km": NEIGHBOR_LIMIT_KM,
            "latitude_band_degrees": LATITUDE_BAND_DEGREES,
            "provenance_codes": {"0": "inactive", "1": "strict_direct", "2": "usable_increment", "3": "same_cell_climatology",
                                   "4": "same_class_month_neighbor_500km", "5": "same_class_month_5degree_latitude_band",
                                   "6": "global_same_class_month", "7": "fixed_barren_0p2"},
            "counts_including_static_and_dynamic": {key: value.tolist() for key, value in counts.items()},
            "outputs": {str(path.name): {"path": str(path.resolve()), "sha256": _sha256(path)} for path in targets[:-1]},
        }
        args.report.parent.mkdir(parents=True, exist_ok=True)
        report_tmp = args.report.with_name(f".{args.report.name}.{token}.tmp")
        report_tmp.write_text(json.dumps(payload, indent=2) + "\n"); os.replace(report_tmp, args.report)
    except BaseException:
        for root in roots:
            root.close()
        for path in temporary.values():
            path.unlink(missing_ok=True)
        raise
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
