#!/usr/bin/env python3
"""Build domain-masked VIC-14 direct-observation albedo candidates."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
from uuid import uuid4

import netCDF4
import numpy as np

from vic_parameter.modis.albedo_vic14 import apply_activity_mask, remap_weighted_field


TIERS = ("strict", "usable")
CLASS_NAMES = (
    "ENF", "EBF", "DNF", "DBF", "mixed forest", "closed shrub",
    "open shrub", "woody savanna", "savanna", "grassland",
    "permanent wetland", "cropland incl. crop-natural mosaic", "urban", "barren",
)


def _read(variable, key):
    return np.ma.asarray(variable[key]).astype("float32").filled(np.nan)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(8 * 1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def _variable(root, name, first, dtype="f4", fill=np.nan):
    return root.createVariable(
        name, dtype, (first, "veg_class", "lat", "lon"), fill_value=fill,
        zlib=True, complevel=4, shuffle=True, fletcher32=True,
        chunksizes=(1, 1, 120, 240),
    )


def _create(path: Path, lat, lon, *, dynamic: bool):
    path.parent.mkdir(parents=True, exist_ok=True)
    root = netCDF4.Dataset(path, "w", format="NETCDF4")
    first = "time" if dynamic else "month"
    root.createDimension(first, 240 if dynamic else 12)
    root.createDimension("veg_class", 14)
    root.createDimension("lat", len(lat)); root.createDimension("lon", len(lon))
    root.createVariable("lat", "f8", ("lat",))[:] = lat
    root.createVariable("lon", "f8", ("lon",))[:] = lon
    vc = root.createVariable("veg_class", "i2", ("veg_class",)); vc[:] = np.arange(1, 15)
    vc.class_names = "; ".join(f"{i + 1} {name}" for i, name in enumerate(CLASS_NAMES))
    if dynamic:
        time = root.createVariable("time", "i4", ("time",))
        time.units = "months since 2003-01-01"; time.calendar = "standard"
        time[:] = np.arange(240)
    else:
        root.createVariable("month", "i2", ("month",))[:] = np.arange(1, 13)
    root.product = "MCD43A3 albedo WSA shortwave"
    root.product_status = "candidate_direct_observations_no_gapfill"
    root.class_mapping = (
        "LC_Type2 raw 0 excluded; 1-11 -> VIC 1-11; raw 12+14 support-weighted "
        "-> VIC 12; raw 13 -> VIC 13; raw 15 -> VIC 14"
    )
    root.activity_rule = "annual VIC-14 Cv > 0 after locked Cv > 0.001 threshold and normalization"
    root.domain = "VIC global 5 arc-minute no-Greenland domain inherited from annual Cv"
    return root


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--annual-pattern", required=True)
    parser.add_argument("--cv", type=Path, required=True)
    parser.add_argument("--dynamic-output", type=Path, required=True)
    parser.add_argument("--static-output", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--lat-block", type=int, default=24)
    args = parser.parse_args()
    targets = (args.dynamic_output, args.static_output, args.report)
    if any(path.exists() for path in targets):
        raise FileExistsError("refusing to overwrite an existing candidate output")
    annual = [Path(args.annual_pattern.format(year=year)) for year in range(2003, 2023)]
    missing = [str(path) for path in annual if not path.is_file()]
    if missing:
        raise FileNotFoundError(f"missing annual mosaics: {missing}")

    token = uuid4().hex
    dtmp = args.dynamic_output.with_name(f".{args.dynamic_output.name}.{token}.tmp.nc")
    stmp = args.static_output.with_name(f".{args.static_output.name}.{token}.tmp.nc")
    dynamic = static = None
    stats = {tier: {"direct": 0, "active": 0} for tier in TIERS}
    try:
        with netCDF4.Dataset(args.cv) as cvsrc, netCDF4.Dataset(annual[0]) as first:
            years = np.asarray(cvsrc["year"][:])
            if not np.array_equal(years, np.arange(2003, 2023)):
                raise ValueError("Cv must contain annual years 2003-2022")
            if len(cvsrc.dimensions["veg_class"]) != 14:
                raise ValueError("Cv must use VIC-14")
            lat = np.asarray(first["lat"][:]); lon = np.asarray(first["lon"][:])
            if not np.array_equal(lat, cvsrc["lat"][:]) or not np.array_equal(lon, cvsrc["lon"][:]):
                raise ValueError("annual albedo and Cv coordinates differ")
            dynamic = _create(dtmp, lat, lon, dynamic=True)
            static = _create(stmp, lat, lon, dynamic=False)
            dvars = {}; svars = {}
            for tier in TIERS:
                dvars[tier] = {
                    "field": _variable(dynamic, f"albedo_wsa_{tier}", "time"),
                    "support": _variable(dynamic, f"weighted_subcell_days_{tier}", "time"),
                    "days": _variable(dynamic, f"valid_temporal_days_{tier}", "time"),
                }
                svars[tier] = {
                    "field": _variable(static, f"albedo_wsa_{tier}", "month"),
                    "support": _variable(static, f"weighted_subcell_days_{tier}", "month"),
                    "days": _variable(static, f"valid_temporal_days_{tier}", "month"),
                    "count": _variable(static, f"valid_year_count_{tier}", "month", "u1", 255),
                }
            for start in range(0, len(lat), args.lat_block):
                stop = min(start + args.lat_block, len(lat))
                accum = {tier: {
                    "num": np.zeros((12, 14, stop-start, len(lon)), dtype="f8"),
                    "support": np.zeros((12, 14, stop-start, len(lon)), dtype="f8"),
                    "days_num": np.zeros((12, 14, stop-start, len(lon)), dtype="f8"),
                    "count": np.zeros((12, 14, stop-start, len(lon)), dtype="u1"),
                } for tier in TIERS}
                for yi, path in enumerate(annual):
                    cv = _read(cvsrc["Cv"], (yi, slice(None), slice(start, stop), slice(None)))
                    active = np.isfinite(cv) & (cv > 0)
                    with netCDF4.Dataset(path) as source:
                        if len(source.dimensions["veg_class"]) != 16:
                            raise ValueError(f"annual input is not LC_Type2-16: {path}")
                        for tier in TIERS:
                            raw_field = _read(source[f"albedo_wsa_{tier}"],
                                              (slice(None), slice(None), slice(start, stop), slice(None)))
                            raw_support = _read(source[f"weighted_subcell_days_{tier}"],
                                                (slice(None), slice(None), slice(start, stop), slice(None)))
                            raw_days = _read(source[f"valid_temporal_days_{tier}"],
                                             (slice(None), slice(None), slice(start, stop), slice(None)))
                            fields=[]; supports=[]; days=[]
                            for month in range(12):
                                field, support = remap_weighted_field(raw_field[month], raw_support[month])
                                day, _ = remap_weighted_field(raw_days[month], raw_support[month])
                                fields.append(field); supports.append(support); days.append(day)
                            field = apply_activity_mask(np.stack(fields), cv)
                            support = apply_activity_mask(np.stack(supports), cv)
                            day = apply_activity_mask(np.stack(days), cv)
                            valid = np.isfinite(field) & (support > 0)
                            field = np.where(valid, field, np.nan).astype("f4")
                            support = np.where(valid, support, np.nan).astype("f4")
                            day = np.where(valid, day, np.nan).astype("f4")
                            base = yi * 12
                            dvars[tier]["field"][base:base+12, :, start:stop, :] = field
                            dvars[tier]["support"][base:base+12, :, start:stop, :] = support
                            dvars[tier]["days"][base:base+12, :, start:stop, :] = day
                            ac = accum[tier]
                            ac["num"] += np.where(valid, field * support, 0)
                            ac["support"] += np.where(valid, support, 0)
                            ac["days_num"] += np.where(valid, day * support, 0)
                            ac["count"] += valid.astype("u1")
                            stats[tier]["direct"] += int(valid.sum())
                            stats[tier]["active"] += int(np.broadcast_to(active, valid.shape).sum())
                for tier in TIERS:
                    ac = accum[tier]
                    mean = np.full(ac["num"].shape, np.nan, dtype="f4")
                    days = np.full(ac["num"].shape, np.nan, dtype="f4")
                    np.divide(ac["num"], ac["support"], out=mean, where=ac["support"] > 0)
                    np.divide(ac["days_num"], ac["support"], out=days, where=ac["support"] > 0)
                    svars[tier]["field"][:, :, start:stop, :] = mean
                    svars[tier]["support"][:, :, start:stop, :] = np.where(ac["support"] > 0, ac["support"], np.nan)
                    svars[tier]["days"][:, :, start:stop, :] = days
                    svars[tier]["count"][:, :, start:stop, :] = np.where(ac["count"] > 0, ac["count"], 255)
                dynamic.sync(); static.sync()
            dynamic.close(); dynamic = None; static.close(); static = None
        os.replace(dtmp, args.dynamic_output); os.replace(stmp, args.static_output)
        report = {
            "status": "candidate_direct_observations_no_gapfill", "years": "2003-2022",
            "class_mapping": "Dropper VIC-14; raw 12+14 merged by weighted_subcell_days",
            "activity_rule": "annual thresholded dynamic Cv > 0", "stats": stats,
            "outputs": {
                "dynamic": {"path": str(args.dynamic_output.resolve()), "sha256": _sha256(args.dynamic_output)},
                "static": {"path": str(args.static_output.resolve()), "sha256": _sha256(args.static_output)},
            },
        }
        args.report.parent.mkdir(parents=True, exist_ok=True)
        rtmp = args.report.with_name(f".{args.report.name}.{token}.tmp")
        rtmp.write_text(json.dumps(report, indent=2) + "\n"); os.replace(rtmp, args.report)
    except BaseException:
        if dynamic is not None: dynamic.close()
        if static is not None: static.close()
        dtmp.unlink(missing_ok=True); stmp.unlink(missing_ok=True)
        raise
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
