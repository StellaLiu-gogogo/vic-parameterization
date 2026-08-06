#!/usr/bin/env python3
"""Build physical-value maps and statistics for a global MCD43A3 mosaic."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from uuid import uuid4

import cartopy.crs as ccrs
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import netCDF4
import numpy as np

from vic_parameter.albedo_qa import seasonal_amplitude, summarize_values


TIERS = ("strict", "usable")
LC_TYPE2_NAMES = (
    "Water", "ENF", "EBF", "DNF", "DBF", "MF", "CSH", "OSH",
    "WSA", "SAV", "GRA", "WET", "CRO", "URB", "CNM", "NonVeg",
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--diagnostic-output", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--figure-dir", type=Path, required=True)
    parser.add_argument("--months", type=int, nargs="+", default=[1, 4, 7, 10])
    parser.add_argument("--lat-block", type=int, default=24)
    parser.add_argument("--plot-stride", type=int, default=4)
    return parser.parse_args()


def _read(variable, key) -> np.ndarray:
    values = variable[key]
    if np.ma.isMaskedArray(values):
        values = values.filled(np.nan)
    return np.asarray(values, dtype="float64")


def _merge_stats(target: dict, update: dict) -> None:
    for key in (
        "supported_count", "valid_count", "missing_value_with_support_count",
        "below_zero_count", "above_one_count",
    ):
        target[key] += update[key]
    target["sum"] += update["sum"]
    if update["minimum"] is not None:
        target["minimum"] = (
            update["minimum"] if target["minimum"] is None
            else min(target["minimum"], update["minimum"])
        )
        target["maximum"] = (
            update["maximum"] if target["maximum"] is None
            else max(target["maximum"], update["maximum"])
        )


def _empty_stats() -> dict:
    return {
        "supported_count": 0, "valid_count": 0,
        "missing_value_with_support_count": 0,
        "below_zero_count": 0, "above_one_count": 0,
        "minimum": None, "maximum": None, "sum": 0.0,
    }


def _map(axis, data, lon, lat, *, title, cmap="viridis", vmin=0, vmax=1):
    mesh = axis.pcolormesh(
        lon, lat, data, transform=ccrs.PlateCarree(), shading="auto",
        cmap=cmap, vmin=vmin, vmax=vmax, rasterized=True,
    )
    axis.coastlines(resolution="110m", linewidth=0.35)
    axis.set_global()
    axis.set_title(title, fontsize=9)
    return mesh


def _save(fig, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".partial")
    fig.savefig(temporary, dpi=170, bbox_inches="tight", format="png")
    plt.close(fig)
    os.replace(temporary, path)


def _create_diagnostic(path: Path, lat, lon, months, source: Path):
    root = netCDF4.Dataset(path, "w", format="NETCDF4")
    root.createDimension("selected_month", len(months))
    root.createDimension("veg_class", 16)
    root.createDimension("lat", len(lat))
    root.createDimension("lon", len(lon))
    root.createVariable("selected_month", "i2", ("selected_month",))[:] = months
    root.createVariable("veg_class", "i2", ("veg_class",))[:] = np.arange(1, 17)
    root.createVariable("lat", "f8", ("lat",))[:] = lat
    root.createVariable("lon", "f8", ("lon",))[:] = lon
    compression = dict(zlib=True, complevel=4, shuffle=True, fletcher32=True,
                       chunksizes=(1, min(24, len(lat)), min(240, len(lon))))
    for tier in TIERS:
        root.createVariable(
            f"selected_month_composite_{tier}", "f4",
            ("selected_month", "lat", "lon"), fill_value=np.nan, **compression,
        )
        for name in ("annual_mean", "seasonal_amplitude"):
            root.createVariable(
                f"{name}_{tier}", "f4", ("lat", "lon"), fill_value=np.nan,
                zlib=True, complevel=4, shuffle=True, fletcher32=True,
                chunksizes=(min(24, len(lat)), min(240, len(lon))),
            )
    root.createVariable(
        "annual_mean_usable_minus_strict", "f4", ("lat", "lon"),
        fill_value=np.nan, zlib=True, complevel=4, shuffle=True, fletcher32=True,
        chunksizes=(min(24, len(lat)), min(240, len(lon))),
    )
    root.createVariable(
        "annual_mean_by_class_usable", "f4", ("veg_class", "lat", "lon"),
        fill_value=np.nan, zlib=True, complevel=4, shuffle=True, fletcher32=True,
        chunksizes=(1, min(24, len(lat)), min(240, len(lon))),
    )
    root.source = str(source.resolve())
    root.composite_definition = (
        "support-weighted across IGBP classes using weighted_subcell_days; "
        "annual means use the same support over all 12 months"
    )
    root.seasonal_amplitude_definition = (
        "maximum minus minimum of 12 support-weighted monthly composites; "
        "requires at least two supported months"
    )
    return root


def build(args: argparse.Namespace) -> dict:
    if any(path.exists() for path in (args.diagnostic_output, args.report)):
        raise FileExistsError("Refusing to overwrite diagnostic/report")
    if not args.input.is_file():
        raise FileNotFoundError(args.input)
    if len(args.months) != 4 or any(month < 1 or month > 12 for month in args.months):
        raise ValueError("exactly four calendar months in 1..12 are required")
    if len(args.months) != len(set(args.months)):
        raise ValueError("months must be unique")
    if args.lat_block < 1 or args.plot_stride < 1:
        raise ValueError("lat-block and plot-stride must be positive")

    args.diagnostic_output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.diagnostic_output.with_name(
        f".{args.diagnostic_output.name}.{uuid4().hex}.tmp.nc"
    )
    stats = {
        tier: {str(i): _empty_stats() for i in range(1, 17)} for tier in TIERS
    }
    output = None
    try:
        with netCDF4.Dataset(args.input) as source:
            if str(getattr(source, "product", "")) != "MCD43A3":
                raise ValueError("Input is not an MCD43A3 global mosaic")
            year = int(source.year)
            lat = np.asarray(source["lat"][:], dtype="float64")
            lon = np.asarray(source["lon"][:], dtype="float64")
            if len(source.dimensions["month"]) != 12 or len(source.dimensions["veg_class"]) != 16:
                raise ValueError("Expected 12 months and 16 IGBP classes")
            output = _create_diagnostic(temporary, lat, lon, args.months, args.input)
            month_lookup = {month - 1: index for index, month in enumerate(args.months)}
            for lat_start in range(0, lat.size, args.lat_block):
                lat_stop = min(lat_start + args.lat_block, lat.size)
                block = slice(lat_start, lat_stop)
                annual_by_tier = {}
                for tier in TIERS:
                    monthly = np.full((12, lat_stop - lat_start, lon.size), np.nan)
                    annual_num = np.zeros(monthly.shape[1:], dtype="float64")
                    annual_den = np.zeros(monthly.shape[1:], dtype="float64")
                    class_num = np.zeros((16, *monthly.shape[1:]), dtype="float64")
                    class_den = np.zeros_like(class_num)
                    for month in range(12):
                        month_num = np.zeros(monthly.shape[1:], dtype="float64")
                        month_den = np.zeros(monthly.shape[1:], dtype="float64")
                        for klass in range(16):
                            key = (month, klass, block, slice(None))
                            values = _read(source[f"albedo_wsa_{tier}"], key)
                            support = _read(source[f"weighted_subcell_days_{tier}"], key)
                            valid = np.isfinite(values) & np.isfinite(support) & (support > 0)
                            weighted = np.where(valid, values * support, 0.0)
                            weights = np.where(valid, support, 0.0)
                            month_num += weighted
                            month_den += weights
                            annual_num += weighted
                            annual_den += weights
                            if tier == "usable":
                                class_num[klass] += weighted
                                class_den[klass] += weights
                            _merge_stats(
                                stats[tier][str(klass + 1)],
                                summarize_values(values, support),
                            )
                        np.divide(
                            month_num, month_den, out=monthly[month],
                            where=month_den > 0,
                        )
                        if month in month_lookup:
                            output[f"selected_month_composite_{tier}"][
                                month_lookup[month], block, :
                            ] = monthly[month].astype("float32")
                    annual = np.full(monthly.shape[1:], np.nan)
                    np.divide(annual_num, annual_den, out=annual, where=annual_den > 0)
                    output[f"annual_mean_{tier}"][block, :] = annual.astype("float32")
                    output[f"seasonal_amplitude_{tier}"][block, :] = seasonal_amplitude(
                        monthly
                    ).astype("float32")
                    annual_by_tier[tier] = annual
                    if tier == "usable":
                        class_annual = np.full_like(class_num, np.nan)
                        np.divide(
                            class_num, class_den, out=class_annual, where=class_den > 0
                        )
                        output["annual_mean_by_class_usable"][:, block, :] = (
                            class_annual.astype("float32")
                        )
                output["annual_mean_usable_minus_strict"][block, :] = (
                    annual_by_tier["usable"] - annual_by_tier["strict"]
                ).astype("float32")
                output.sync()
        output.close()
        output = None
        os.replace(temporary, args.diagnostic_output)
    except BaseException:
        if output is not None:
            output.close()
        temporary.unlink(missing_ok=True)
        raise

    for tier in TIERS:
        for klass in stats[tier].values():
            klass["total_month_gridcell_slots"] = int(12 * lat.size * lon.size)
            klass["unsupported_count"] = (
                klass["total_month_gridcell_slots"] - klass["supported_count"]
            )
            klass["mean"] = (
                klass["sum"] / klass["valid_count"] if klass["valid_count"] else None
            )
    report = {
        "schema_version": 1,
        "product": "MCD43A3",
        "year": year,
        "input": str(args.input.resolve()),
        "diagnostic_output": str(args.diagnostic_output.resolve()),
        "selected_months": args.months,
        "aggregation": {
            "monthly": "weighted by weighted_subcell_days across 16 IGBP classes",
            "annual": "weighted by weighted_subcell_days across classes and months",
            "seasonal_amplitude": "max minus min of supported monthly composites",
        },
        "physical_expected_range": [0.0, 1.0],
        "class_axis": "intermediate slot 1..16 = LC_Type2 raw class 0..15 + 1; not VIC-ready",
        "class_names": {
            str(i + 1): f"LC_Type2 raw {i} {name}"
            for i, name in enumerate(LC_TYPE2_NAMES)
        },
        "class_statistics": stats,
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    tmp_report = args.report.with_name(f".{args.report.name}.{uuid4().hex}.tmp")
    tmp_report.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    os.replace(tmp_report, args.report)
    return report


def plot(args: argparse.Namespace, report: dict) -> None:
    stride = args.plot_stride
    with netCDF4.Dataset(args.diagnostic_output) as root:
        lon = np.asarray(root["lon"][::stride])
        lat = np.asarray(root["lat"][::stride])
        months = np.asarray(root["selected_month"][:])
        for tier in TIERS:
            fig, axes = plt.subplots(
                2, 2, figsize=(14, 7.5), subplot_kw={"projection": ccrs.Robinson()},
                constrained_layout=True,
            )
            mesh = None
            for index, (month, axis) in enumerate(zip(months, axes.flat)):
                data = _read(
                    root[f"selected_month_composite_{tier}"],
                    (index, slice(None, None, stride), slice(None, None, stride)),
                )
                mesh = _map(
                    axis, data, lon, lat, title=f"{report['year']}-{month:02d}",
                    vmin=0, vmax=0.6,
                )
            fig.colorbar(mesh, ax=axes, orientation="horizontal", shrink=0.65,
                         label="white-sky albedo (1)")
            fig.suptitle(
                f"MCD43A3 {report['year']} {tier}: support-weighted all-class albedo"
            )
            _save(
                fig, args.figure_dir /
                f"MCD43A3_{report['year']}_{tier}_physical_selected_months.png",
            )

        fig, axes = plt.subplots(
            2, 2, figsize=(14, 8), subplot_kw={"projection": ccrs.Robinson()},
            constrained_layout=True,
        )
        panels = [
            ("annual_mean_strict", "Strict annual mean", "viridis", 0, 0.6),
            ("annual_mean_usable", "Usable annual mean", "viridis", 0, 0.6),
            ("seasonal_amplitude_usable", "Usable seasonal amplitude", "magma", 0, 0.35),
            ("annual_mean_usable_minus_strict", "Usable − strict annual mean",
             "coolwarm", -0.08, 0.08),
        ]
        meshes = []
        for axis, (variable, title, cmap, low, high) in zip(axes.flat, panels):
            data = _read(
                root[variable],
                (slice(None, None, stride), slice(None, None, stride)),
            )
            meshes.append(_map(axis, data, lon, lat, title=title, cmap=cmap,
                               vmin=low, vmax=high))
            fig.colorbar(meshes[-1], ax=axis, orientation="horizontal", shrink=0.7)
        fig.suptitle(f"MCD43A3 {report['year']} physical summary (albedo, unitless)")
        _save(fig, args.figure_dir / f"MCD43A3_{report['year']}_physical_summary.png")

        fig, axes = plt.subplots(
            4, 4, figsize=(16, 10), subplot_kw={"projection": ccrs.Robinson()},
            constrained_layout=True,
        )
        mesh = None
        class_stride = max(stride, 6)
        class_lon = np.asarray(root["lon"][::class_stride])
        class_lat = np.asarray(root["lat"][::class_stride])
        for klass, axis in enumerate(axes.flat):
            data = _read(
                root["annual_mean_by_class_usable"],
                (klass, slice(None, None, class_stride), slice(None, None, class_stride)),
            )
            mesh = _map(
                axis,
                data,
                class_lon,
                class_lat,
                title=f"slot {klass + 1}: raw {klass} {LC_TYPE2_NAMES[klass]}",
                vmin=0,
                vmax=0.6,
            )
        fig.colorbar(mesh, ax=axes, orientation="horizontal", shrink=0.55,
                     label="annual support-weighted white-sky albedo (1)")
        fig.suptitle(
            f"MCD43A3 {report['year']} usable annual albedo by LC_Type2 raw class"
        )
        _save(
            fig, args.figure_dir /
            f"MCD43A3_{report['year']}_usable_physical_by_LCType2_raw_class.png",
        )


def main() -> None:
    args = parse_args()
    report = build(args)
    plot(args, report)
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
