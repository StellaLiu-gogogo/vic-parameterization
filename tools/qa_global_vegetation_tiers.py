#!/usr/bin/env python3
"""Streaming global strict-versus-usable QA for LAI, NDVI, or fcanopy."""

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

from vic_parameter.vegetation_tier_qa import linear_summary, weighted_mean

RANGES = {"lai": (0.0, 10.0), "ndvi": (-1.0, 1.0), "fcanopy": (0.0, 1.0)}
CLASS_NAMES = (
    "ENF", "EBF", "DNF", "DBF", "MF", "CSH", "OSH", "WSA",
    "SAV", "GRA", "WET", "CRO", "URB", "CNM", "SNO", "BAR",
)
REGIONS = {
    "amazon": (-82, -44, -22, 10),
    "sahel": (-18, 40, 8, 22),
    "europe": (-12, 42, 34, 72),
    "east_asia": (95, 145, 18, 55),
}


def _read(var, key):
    data = var[key]
    return np.asarray(data.filled(np.nan) if np.ma.isMaskedArray(data) else data,
                      dtype="float64")


def _atomic_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    tmp.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    os.replace(tmp, path)


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--input", type=Path, required=True)
    p.add_argument("--static-input", type=Path, required=True)
    p.add_argument("--variable", choices=sorted(RANGES), required=True)
    p.add_argument("--diagnostic-output", type=Path, required=True)
    p.add_argument("--report", type=Path, required=True)
    p.add_argument("--figure-dir", type=Path, required=True)
    p.add_argument("--lat-block", type=int, default=24)
    p.add_argument("--time-block", type=int, default=12)
    p.add_argument("--plot-stride", type=int, default=4)
    return p.parse_args()


def _new_diagnostic(path, lat, lon, source, variable):
    root = netCDF4.Dataset(path, "w", format="NETCDF4")
    root.createDimension("lat", len(lat)); root.createDimension("lon", len(lon))
    root.createVariable("lat", "f8", ("lat",))[:] = lat
    root.createVariable("lon", "f8", ("lon",))[:] = lon
    kw = dict(zlib=True, complevel=4, shuffle=True, fletcher32=True,
              chunksizes=(min(48, len(lat)), min(240, len(lon))))
    for name in (
        "strict_valid_fraction", "usable_valid_fraction", "usable_added_fraction",
        "strict_only_fraction", "overlap_mean_absolute_difference",
        "overlap_mean_signed_difference",
    ):
        root.createVariable(name, "f4", ("lat", "lon"), fill_value=np.nan, **kw)
    root.source = str(source.resolve())
    root.variable = variable
    root.fraction_denominator = "240 months x 16 IGBP classes"
    root.difference_definition = "usable minus strict, only where both are finite"
    return root


def build(a):
    for path in (a.diagnostic_output, a.report):
        if path.exists():
            raise FileExistsError(f"Refusing overwrite: {path}")
    low, high = RANGES[a.variable]
    static_check = {
        tier: {"compared": 0, "missing_expected": 0, "maximum_absolute_difference": 0.0}
        for tier in ("strict", "usable")
    }
    temporary = a.diagnostic_output.with_name(
        f".{a.diagnostic_output.name}.{uuid4().hex}.tmp.nc"
    )
    a.diagnostic_output.parent.mkdir(parents=True, exist_ok=True)
    output = None
    try:
        with netCDF4.Dataset(a.input) as src, netCDF4.Dataset(a.static_input) as static:
            if len(src.dimensions["time"]) != 240 or len(src.dimensions["veg_class"]) != 16:
                raise ValueError("Expected 240 months and 16 IGBP classes")
            if len(static.dimensions["month"]) != 12:
                raise ValueError("Expected 12-month static climatology")
            lat = np.asarray(src["lat"][:]); lon = np.asarray(src["lon"][:])
            years = np.arange(2003, 2023)
            shape = (240, 16)
            numerator = {tier: np.zeros(shape) for tier in ("strict", "usable")}
            support_sum = {tier: np.zeros(shape) for tier in ("strict", "usable")}
            valid_count = {tier: np.zeros(shape, dtype="int64")
                           for tier in ("strict", "usable")}
            total = {tier: 0 for tier in ("strict", "usable")}
            below = {tier: 0 for tier in ("strict", "usable")}
            above = {tier: 0 for tier in ("strict", "usable")}
            minimum = {tier: np.inf for tier in ("strict", "usable")}
            maximum = {tier: -np.inf for tier in ("strict", "usable")}
            overlap_sum = np.zeros(shape); overlap_abs = np.zeros(shape)
            overlap_count = np.zeros(shape, dtype="int64")
            added_count = np.zeros(shape, dtype="int64")
            strict_only_count = np.zeros(shape, dtype="int64")
            output = _new_diagnostic(temporary, lat, lon, a.input, a.variable)
            slots = 240 * 16
            for y0 in range(0, len(lat), a.lat_block):
                y1 = min(y0 + a.lat_block, len(lat))
                map_valid = {tier: np.zeros((y1-y0, len(lon)), dtype="uint32")
                             for tier in ("strict", "usable")}
                map_added = np.zeros_like(map_valid["strict"])
                map_strict_only = np.zeros_like(map_added)
                map_delta = np.zeros(map_added.shape); map_abs = np.zeros(map_added.shape)
                map_overlap = np.zeros_like(map_added)
                climatology_num = {
                    tier: np.zeros((12, 16, y1-y0, len(lon)), dtype="float64")
                    for tier in ("strict", "usable")
                }
                climatology_den = {
                    tier: np.zeros((12, 16, y1-y0, len(lon)), dtype="float64")
                    for tier in ("strict", "usable")
                }
                for t0 in range(0, 240, a.time_block):
                    t1 = min(t0 + a.time_block, 240)
                    key = (slice(t0, t1), slice(None), slice(y0, y1), slice(None))
                    values = {}
                    supports = {}
                    for tier in ("strict", "usable"):
                        values[tier] = _read(src[f"{a.variable}_{tier}"], key)
                        supports[tier] = _read(src[f"weighted_subcell_days_{tier}"], key)
                        finite = np.isfinite(values[tier])
                        valid = finite & np.isfinite(supports[tier]) & (supports[tier] > 0)
                        safe_support = np.where(valid, supports[tier], 0)
                        for local_t, global_t in enumerate(range(t0, t1)):
                            month = global_t % 12
                            climatology_num[tier][month] += np.where(
                                valid[local_t],
                                values[tier][local_t] * supports[tier][local_t], 0,
                            )
                            climatology_den[tier][month] += safe_support[local_t]
                        numerator[tier][t0:t1] += np.sum(
                            np.where(valid, values[tier] * supports[tier], 0),
                            axis=(2, 3),
                        )
                        support_sum[tier][t0:t1] += safe_support.sum(axis=(2, 3))
                        valid_count[tier][t0:t1] += valid.sum(axis=(2, 3))
                        map_valid[tier] += valid.sum(axis=(0, 1)).astype("uint32")
                        selected = values[tier][valid]
                        total[tier] += int(valid.sum())
                        below[tier] += int((selected < low).sum())
                        above[tier] += int((selected > high).sum())
                        if selected.size:
                            minimum[tier] = min(minimum[tier], float(selected.min()))
                            maximum[tier] = max(maximum[tier], float(selected.max()))
                    sv = np.isfinite(values["strict"]) & (supports["strict"] > 0)
                    uv = np.isfinite(values["usable"]) & (supports["usable"] > 0)
                    both = sv & uv
                    added = ~sv & uv
                    strict_only = sv & ~uv
                    delta = np.where(both, values["usable"] - values["strict"], 0)
                    overlap_sum[t0:t1] += delta.sum(axis=(2, 3))
                    overlap_abs[t0:t1] += np.abs(delta).sum(axis=(2, 3))
                    overlap_count[t0:t1] += both.sum(axis=(2, 3))
                    added_count[t0:t1] += added.sum(axis=(2, 3))
                    strict_only_count[t0:t1] += strict_only.sum(axis=(2, 3))
                    map_added += added.sum(axis=(0, 1)).astype("uint32")
                    map_strict_only += strict_only.sum(axis=(0, 1)).astype("uint32")
                    map_delta += delta.sum(axis=(0, 1))
                    map_abs += np.abs(delta).sum(axis=(0, 1))
                    map_overlap += both.sum(axis=(0, 1)).astype("uint32")
                block = slice(y0, y1)
                output["strict_valid_fraction"][block] = map_valid["strict"] / slots
                output["usable_valid_fraction"][block] = map_valid["usable"] / slots
                output["usable_added_fraction"][block] = map_added / slots
                output["strict_only_fraction"][block] = map_strict_only / slots
                output["overlap_mean_absolute_difference"][block] = weighted_mean(
                    map_abs, map_overlap
                )
                output["overlap_mean_signed_difference"][block] = weighted_mean(
                    map_delta, map_overlap
                )
                for tier in ("strict", "usable"):
                    expected = weighted_mean(
                        climatology_num[tier], climatology_den[tier]
                    )
                    actual = _read(
                        static[f"{a.variable}_{tier}"],
                        (slice(None), slice(None), block, slice(None)),
                    )
                    finite_expected = np.isfinite(expected)
                    finite_actual = np.isfinite(actual)
                    compared = finite_expected & finite_actual
                    static_check[tier]["compared"] += int(compared.sum())
                    static_check[tier]["missing_expected"] += int(
                        (finite_expected & ~finite_actual).sum()
                    )
                    if np.any(compared):
                        static_check[tier]["maximum_absolute_difference"] = max(
                            static_check[tier]["maximum_absolute_difference"],
                            float(np.max(np.abs(actual[compared] - expected[compared]))),
                        )
                output.sync()
            output.close(); output = None
        os.replace(temporary, a.diagnostic_output)
    except BaseException:
        if output is not None:
            output.close()
        temporary.unlink(missing_ok=True)
        raise

    means = {tier: weighted_mean(numerator[tier], support_sum[tier])
             for tier in ("strict", "usable")}
    class_report = {}
    for k in range(16):
        entry = {}
        for tier in ("strict", "usable"):
            annual_num = numerator[tier][:, k].reshape(20, 12).sum(axis=1)
            annual_den = support_sum[tier][:, k].reshape(20, 12).sum(axis=1)
            annual = weighted_mean(annual_num, annual_den)
            monthly_num = numerator[tier][:, k].reshape(20, 12).sum(axis=0)
            monthly_den = support_sum[tier][:, k].reshape(20, 12).sum(axis=0)
            climatology = weighted_mean(monthly_num, monthly_den)
            entry[tier] = {
                "monthly_climatology": [None if not np.isfinite(x) else float(x)
                                        for x in climatology],
                "seasonal_amplitude": (
                    float(np.nanmax(climatology) - np.nanmin(climatology))
                    if np.isfinite(climatology).sum() >= 2 else None
                ),
                "annual_means": [None if not np.isfinite(x) else float(x) for x in annual],
                "interannual": linear_summary(years, annual),
                "valid_slots": int(valid_count[tier][:, k].sum()),
            }
        both = overlap_count[:, k] > 0
        entry["tier_difference"] = {
            "usable_added_slots": int(added_count[:, k].sum()),
            "strict_only_slots": int(strict_only_count[:, k].sum()),
            "overlap_slots": int(overlap_count[:, k].sum()),
            "overlap_mean_absolute_difference": (
                float(overlap_abs[:, k].sum() / overlap_count[:, k].sum())
                if np.any(both) else None
            ),
            "overlap_mean_signed_difference": (
                float(overlap_sum[:, k].sum() / overlap_count[:, k].sum())
                if np.any(both) else None
            ),
        }
        class_report[str(k + 1)] = {"name": CLASS_NAMES[k], **entry}
    report = {
        "schema_version": 1,
        "input": str(a.input.resolve()),
        "static_input": str(a.static_input.resolve()),
        "variable": a.variable,
        "period": "2003-2022",
        "expected_range": [low, high],
        "weighting_note": (
            "Means use weighted_subcell_days. Global class time series are support-weighted, "
            "not land-area weighted; coverage counts are unweighted 5-minute class-cell slots."
        ),
        "global_physical": {
            tier: {
                "valid_slots": total[tier],
                "minimum": None if not np.isfinite(minimum[tier]) else minimum[tier],
                "maximum": None if not np.isfinite(maximum[tier]) else maximum[tier],
                "below_expected_range": below[tier],
                "above_expected_range": above[tier],
            } for tier in ("strict", "usable")
        },
        "global_tier_relationship": {
            "usable_added_slots": int(added_count.sum()),
            "strict_only_slots": int(strict_only_count.sum()),
            "overlap_slots": int(overlap_count.sum()),
            "overlap_mean_absolute_difference": (
                float(overlap_abs.sum() / overlap_count.sum())
                if overlap_count.sum() else None
            ),
            "overlap_mean_signed_difference": (
                float(overlap_sum.sum() / overlap_count.sum())
                if overlap_count.sum() else None
            ),
        },
        "static_reproduction_check": static_check,
        "classes": class_report,
        "diagnostic_output": str(a.diagnostic_output.resolve()),
    }
    _atomic_json(a.report, report)
    return report


def _save(fig, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".partial")
    fig.savefig(tmp, dpi=170, bbox_inches="tight", format="png")
    plt.close(fig); os.replace(tmp, path)


def plot(a, report):
    a.figure_dir.mkdir(parents=True, exist_ok=True)
    stride = a.plot_stride
    with netCDF4.Dataset(a.diagnostic_output) as root:
        lat = root["lat"][::stride]; lon = root["lon"][::stride]
        fields = [
            ("strict_valid_fraction", "Strict valid fraction", "viridis", 0, 1),
            ("usable_valid_fraction", "Usable valid fraction", "viridis", 0, 1),
            ("usable_added_fraction", "Usable-added fraction", "magma", 0, None),
            ("overlap_mean_absolute_difference", "Overlap mean |usable-strict|",
             "magma", 0, None),
        ]
        fig, axes = plt.subplots(2, 2, figsize=(14, 7.5),
            subplot_kw={"projection": ccrs.Robinson()}, constrained_layout=True)
        for ax, (name, title, cmap, vmin, vmax) in zip(axes.flat, fields):
            z = _read(root[name], (slice(None, None, stride), slice(None, None, stride)))
            mesh = ax.pcolormesh(lon, lat, z, transform=ccrs.PlateCarree(),
                                 shading="auto", cmap=cmap, vmin=vmin, vmax=vmax,
                                 rasterized=True)
            ax.coastlines(resolution="110m", linewidth=.35); ax.set_global()
            ax.set_title(title); fig.colorbar(mesh, ax=ax, shrink=.65)
        fig.suptitle(f"{a.variable.upper()} strict vs usable, 2003–2022")
        _save(fig, a.figure_dir / f"{a.variable}_global_tier_evidence.png")
        for region, extent in REGIONS.items():
            fig, axes = plt.subplots(1, 2, figsize=(12, 4.3),
                subplot_kw={"projection": ccrs.PlateCarree()}, constrained_layout=True)
            for ax, name, title in zip(
                axes, ("usable_added_fraction", "overlap_mean_absolute_difference"),
                ("Usable-added fraction", "Overlap mean absolute difference"),
            ):
                z = _read(root[name], (slice(None, None, stride), slice(None, None, stride)))
                mesh = ax.pcolormesh(lon, lat, z, transform=ccrs.PlateCarree(),
                                     shading="auto", cmap="magma", vmin=0,
                                     rasterized=True)
                ax.coastlines(resolution="110m", linewidth=.45)
                ax.set_extent(extent, ccrs.PlateCarree()); ax.set_title(title)
                fig.colorbar(mesh, ax=ax, shrink=.72)
            fig.suptitle(f"{a.variable.upper()} tier evidence: {region}")
            _save(fig, a.figure_dir / f"{a.variable}_{region}_tier_evidence.png")
    classes = report["classes"]
    x = np.arange(1, 17)
    strict = [classes[str(i)]["strict"]["valid_slots"] for i in x]
    usable = [classes[str(i)]["usable"]["valid_slots"] for i in x]
    added = [classes[str(i)]["tier_difference"]["usable_added_slots"] for i in x]
    fig, ax = plt.subplots(figsize=(12, 4.5), constrained_layout=True)
    ax.plot(x, strict, "o-", label="strict"); ax.plot(x, usable, "o-", label="usable")
    ax.bar(x, added, alpha=.25, label="usable-added")
    ax.set_xticks(x, CLASS_NAMES, rotation=45); ax.set_ylabel("valid class-cell months")
    ax.grid(alpha=.25); ax.legend()
    _save(fig, a.figure_dir / f"{a.variable}_class_coverage.png")


def main():
    args = parse_args()
    report = build(args)
    plot(args, report)


if __name__ == "__main__":
    main()
