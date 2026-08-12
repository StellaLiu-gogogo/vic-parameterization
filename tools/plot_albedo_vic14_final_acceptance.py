#!/usr/bin/env python3
"""Generate formal acceptance figures for the selected VIC-14 albedo candidate."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

import cartopy.crs as ccrs
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import netCDF4
import numpy as np


CLASSES = ("ENF", "EBF", "DNF", "DBF", "mixed-forest", "closed-shrub", "open-shrub",
           "woody-savanna", "savanna", "grassland", "wetland-empty", "cropland", "urban", "barren")
MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
REGIONS = {
    "high-latitude-snow": (-180, 180, 55, 84), "sahara": (-20, 40, 10, 35),
    "arabian-peninsula": (35, 60, 12, 33), "central-asia": (45, 100, 30, 55),
    "amazon-congo": (-85, 35, -20, 15), "australia": (110, 155, -45, -10),
    "dateline-west": (150, 180, -30, 70), "dateline-east": (-180, -150, -30, 70),
}
PROVENANCE = ((1, "strict direct"), (2, "usable increment"), (3, "same-cell climatology"),
              (4, "same-class/month neighbor <=500 km"), (5, "5-degree latitude band"),
              (6, "global same-class/month"))


def read(variable, key) -> np.ndarray:
    return np.ma.asarray(variable[key]).astype("float32").filled(np.nan)


def save(fig: plt.Figure, path: Path, inventory: list[str]) -> None:
    if path.exists():
        raise FileExistsError(f"refusing to overwrite {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".partial")
    fig.savefig(temporary, dpi=180, bbox_inches="tight", format="png")
    plt.close(fig); os.replace(temporary, path); inventory.append(str(path.resolve()))


def decorate(axis, extent=None) -> None:
    axis.coastlines(resolution="110m", linewidth=0.35)
    axis.set_global() if extent is None else axis.set_extent(extent, crs=ccrs.PlateCarree())


def panels(data, lat, lon, titles, title, path, inventory, rows, columns, *, vmin=0, vmax=0.8,
           cmap="cividis", extent=None, color_label="White-sky shortwave albedo") -> None:
    projection = ccrs.Robinson() if extent is None else ccrs.PlateCarree()
    fig, axes = plt.subplots(rows, columns, figsize=(4 * columns, 2.8 * rows),
                             subplot_kw={"projection": projection}, constrained_layout=True)
    axes = np.asarray(axes).reshape(-1); mesh = None
    for axis, values, subtitle in zip(axes, data, titles):
        mesh = axis.pcolormesh(lon, lat, np.ma.masked_invalid(values), transform=ccrs.PlateCarree(),
                               shading="auto", cmap=cmap, vmin=vmin, vmax=vmax, rasterized=True)
        decorate(axis, extent); axis.set_title(subtitle, fontsize=8)
    for axis in axes[len(data):]:
        axis.set_visible(False)
    fig.colorbar(mesh, ax=axes.tolist(), shrink=0.7, label=color_label)
    fig.suptitle(title, fontsize=11); save(fig, path, inventory)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dynamic", type=Path, required=True); parser.add_argument("--static", type=Path, required=True)
    parser.add_argument("--dynamic-cv", type=Path, required=True); parser.add_argument("--static-cv", type=Path, required=True)
    parser.add_argument("--barren-diagnostic", type=Path, required=True)
    parser.add_argument("--figure-root", type=Path, required=True); parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--stride", type=int, default=4); args = parser.parse_args()
    if args.inventory.exists():
        raise FileExistsError(f"refusing to overwrite {args.inventory}")
    output = args.figure_root; inventory: list[str] = []; stride = args.stride
    strategy = "strict-usable-samecell-neighbor500km-latband5deg-global"
    stem = f"albedo-wsa_VIC14_MODIS-barren_2003-2022_{strategy}_cv-gt-0p001_noglobal"

    with netCDF4.Dataset(args.static) as static_root, netCDF4.Dataset(args.static_cv) as cv_root:
        lat = read(static_root["lat"], slice(None, None, stride)); lon = read(static_root["lon"], slice(None, None, stride))
        static = read(static_root["albedo"], (slice(None), slice(None), slice(None, None, stride), slice(None, None, stride)))
        cv_static = read(cv_root["Cv"], (slice(None), slice(None, None, stride), slice(None, None, stride)))
        cv_static = np.where(np.isfinite(cv_static) & (cv_static > 0), cv_static, 0)
        for klass, name in enumerate(CLASSES):
            panels(static[:, klass], lat, lon, [month.upper() for month in MONTHS],
                   f"Albedo WSA | VIC class {klass + 1:02d} {name} | static 2003-2022 | {strategy} | Cv>0.001 | no-Greenland",
                   output / "by-class" / f"{stem}_static_all-12-months_class-{klass + 1:02d}-{name}_global.png",
                   inventory, 3, 4)
        for month in range(12):
            panels(static[month], lat, lon, [f"{k + 1:02d} {name}" for k, name in enumerate(CLASSES)],
                   f"Albedo WSA | {MONTHS[month].upper()} | static 2003-2022 | all VIC-14 classes | {strategy} | no-Greenland",
                   output / "by-month" / f"{stem}_static_month-{month + 1:02d}-{MONTHS[month]}_all-14-classes_global.png",
                   inventory, 4, 4)
        numerator = np.nansum(np.where(np.isfinite(static), static, 0) * cv_static[None], axis=1)
        denominator = np.sum(cv_static[None] * np.isfinite(static), axis=1)
        weighted = np.divide(numerator, denominator, out=np.full_like(numerator, np.nan), where=denominator > 0)
        panels(weighted, lat, lon, [month.upper() for month in MONTHS],
               f"Cv-weighted grid-cell albedo WSA | static 2003-2022 | MODIS barren | {strategy} | no-Greenland",
               output / "global" / f"{stem}_static_cv-weighted_all-12-months_global.png", inventory, 3, 4)
        for region, extent in REGIONS.items():
            panels(weighted[[0, 3, 6, 9]], lat, lon, [MONTHS[i].upper() for i in (0, 3, 6, 9)],
                   f"Cv-weighted albedo WSA | {region} | representative months | MODIS barren | {strategy}",
                   output / "regional" / f"{stem}_static_cv-weighted_months-01-04-07-10_region-{region}.png",
                   inventory, 2, 2, extent=extent)

    class_provenance = np.zeros((14, 6), dtype="i8"); month_provenance = np.zeros((12, 6), dtype="i8")
    global_series_num = np.zeros(240); global_series_den = np.zeros(240)
    class_series_num = np.zeros((14, 240)); class_series_den = np.zeros((14, 240))
    annual_grid_num = np.zeros((20, len(lat), len(lon))); annual_grid_den = np.zeros_like(annual_grid_num)
    with netCDF4.Dataset(args.dynamic) as dynamic, netCDF4.Dataset(args.dynamic_cv) as cv_dynamic:
        for year in range(20):
            cv = read(cv_dynamic["Cv"], (year, slice(None), slice(None, None, stride), slice(None, None, stride)))
            cv = np.where(np.isfinite(cv) & (cv > 0), cv, 0)
            for month in range(12):
                time = year * 12 + month
                field = read(dynamic["albedo"], (time, slice(None), slice(None, None, stride), slice(None, None, stride)))
                flag = np.asarray(dynamic["albedo_provenance"][time, :, ::stride, ::stride], dtype="u1")
                valid = np.isfinite(field); weighted_field = np.where(valid, field * cv, 0); weights = np.where(valid, cv, 0)
                global_series_num[time] = weighted_field.sum(); global_series_den[time] = weights.sum()
                class_series_num[:, time] = weighted_field.sum(axis=(1, 2)); class_series_den[:, time] = weights.sum(axis=(1, 2))
                annual_grid_num[year] += weighted_field.sum(axis=0); annual_grid_den[year] += weights.sum(axis=0)
                for index, (code, _) in enumerate(PROVENANCE):
                    class_provenance[:, index] += (flag == code).sum(axis=(1, 2))
                    month_provenance[month, index] += int((flag == code).sum())
    series = np.divide(global_series_num, global_series_den, out=np.full(240, np.nan), where=global_series_den > 0)
    class_series = np.divide(class_series_num, class_series_den, out=np.full_like(class_series_num, np.nan), where=class_series_den > 0)
    annual = np.divide(annual_grid_num, annual_grid_den, out=np.full_like(annual_grid_num, np.nan), where=annual_grid_den > 0)
    fig, axes = plt.subplots(2, 1, figsize=(14, 8), constrained_layout=True)
    axes[0].plot(np.arange(240), series, color="#16324f", linewidth=1.5)
    axes[0].set(title="Global Cv-weighted albedo monthly time series", ylabel="Albedo", xlabel="Month since 2003-01")
    for klass, name in enumerate(CLASSES):
        if klass != 10:
            axes[1].plot(np.arange(240), class_series[klass], linewidth=0.8, label=f"{klass + 1:02d} {name}")
    axes[1].set(title="Cv-weighted class albedo monthly time series", ylabel="Albedo", xlabel="Month since 2003-01")
    axes[1].legend(ncol=4, fontsize=7, frameon=False); [axis.grid(alpha=0.25) for axis in axes]
    save(fig, output / "timeseries" / f"{stem}_dynamic_monthly_global-and-VIC14-class_timeseries.png", inventory)
    panels(np.nanstd(annual, axis=0)[None], lat, lon, ["Interannual SD"],
           f"Cv-weighted annual albedo interannual variability | 2003-2022 | MODIS barren | {strategy}",
           output / "variability" / f"{stem}_dynamic_annual_cv-weighted_interannual-SD_global.png",
           inventory, 1, 1, vmin=0, vmax=0.08, cmap="magma", color_label="Albedo SD")

    fig, axes = plt.subplots(1, 2, figsize=(16, 6), constrained_layout=True)
    for axis, values, labels, title in ((axes[0], class_provenance, CLASSES, "By VIC class"),
                                        (axes[1], month_provenance, [m.upper() for m in MONTHS], "By calendar month")):
        fractions = np.divide(values, values.sum(axis=1, keepdims=True), out=np.zeros_like(values, dtype="f8"), where=values.sum(axis=1, keepdims=True) > 0)
        bottom = np.zeros(len(values))
        for index, (_, label) in enumerate(PROVENANCE):
            axis.bar(np.arange(len(values)), fractions[:, index], bottom=bottom, label=label); bottom += fractions[:, index]
        axis.set(xticks=np.arange(len(values)), ylabel="Fraction", ylim=(0, 1), title=title)
        axis.set_xticklabels(labels, rotation=45, ha="right")
    axes[1].legend(ncol=2, fontsize=8, frameon=False)
    save(fig, output / "provenance" / f"{stem}_dynamic_exclusive-provenance_by-class-and-month.png", inventory)

    with netCDF4.Dataset(args.barren_diagnostic) as comparison:
        observed = read(comparison["modis_observed_barren_dynamic_mean"], (slice(None), slice(None, None, stride), slice(None, None, stride)))
        difference = read(comparison["modis_minus_fixed_0p2"], (slice(None), slice(None, None, stride), slice(None, None, stride)))
        impact = read(comparison["grid_cell_cv_weighted_delta"], (slice(None), slice(None, None, stride), slice(None, None, stride)))
    panels(observed, lat, lon, [m.upper() for m in MONTHS], "VIC class 14 MODIS-observed barren albedo | 2003-2022 dynamic mean",
           output / "barren-comparison" / f"{stem}_dynamic_barren-MODIS_all-12-months_global.png", inventory, 3, 4)
    panels(difference, lat, lon, [m.upper() for m in MONTHS], "Barren albedo difference | MODIS-observed minus fixed 0.2",
           output / "barren-comparison" / f"{stem}_dynamic_barren-MODIS-minus-fixed0p2_all-12-months_global.png",
           inventory, 3, 4, vmin=-0.4, vmax=0.4, cmap="RdBu_r", color_label="Albedo difference")
    panels(impact, lat, lon, [m.upper() for m in MONTHS], "Grid-cell Cv-weighted albedo impact | MODIS barren minus fixed 0.2",
           output / "barren-comparison" / f"{stem}_dynamic_gridcell-Cv-weighted_MODIS-minus-fixed0p2_all-12-months_global.png",
           inventory, 3, 4, vmin=-0.25, vmax=0.25, cmap="RdBu_r", color_label="Grid-cell albedo difference")

    payload = {"schema_version": 1, "status": "acceptance_figures_candidate_not_frozen",
               "selected_primary": "MODIS-observed barren", "sensitivity_candidate": "fixed barren 0.2",
               "figure_count": len(inventory), "figures": inventory,
               "coverage": {"classes": 14, "months": 12, "regions": list(REGIONS),
                            "provenance": [label for _, label in PROVENANCE]}}
    args.inventory.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.inventory.with_suffix(args.inventory.suffix + ".partial")
    temporary.write_text(json.dumps(payload, indent=2) + "\n"); os.replace(temporary, args.inventory)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
