#!/usr/bin/env python3
"""QA figures and legacy comparison for the rebuilt water-use sector products."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import cartopy.crs as ccrs
import cartopy.feature as cfeature
import matplotlib.pyplot as plt
import numpy as np
import xarray as xr
from matplotlib.colors import LogNorm, TwoSlopeNorm

REGIONS = {
    "global": (-180, 180, -56, 84),
    "indus": (66, 82, 23, 37),
    "ganges_brahmaputra": (73, 97, 21, 32),
    "north_china_plain": (112, 122, 32, 41),
    "central_valley": (-123, -118, 34, 41),
    "high_plains": (-104, -96, 32, 44),
    "nile": (29, 36, 14, 32),
    "euphrates_tigris": (37, 49, 29, 39),
    "western_europe": (-6, 12, 42, 54),
    "murray_darling": (138, 153, -38, -25),
    "dateline": (172, 180, -46, 66),
    "north_boundary": (-180, 180, 76, 84),
    "south_boundary": (-180, 180, -56, -46),
}
#: Legacy products used only for the comparison panels; the tree root is a CLI
#: argument so the tool is not pinned to one user's paths.
LEGACY_RELPATH = {
    "domestic": "historic/domestic/output/demand/domwith_mm_day_{year}.nc",
    "industrial": "historic/industrial/output/demand/indwith_mm_day_{year}.nc",
}
DEFAULT_LEGACY_ROOT = Path("/lustre/backup/WUR/ESG/marin052/waterUseForcing")


def sub(lon, lat, field, extent):
    x0, x1, y0, y1 = extent
    xi = np.nonzero((lon >= x0) & (lon <= x1))[0]
    yi = np.nonzero((lat >= y0) & (lat <= y1))[0]
    return lon[xi], lat[yi], field[np.ix_(yi, xi)]


def panel(ax, lon, lat, data, extent, cmap, norm, title):
    ax.set_extent(extent, crs=ccrs.PlateCarree())
    ax.add_feature(cfeature.COASTLINE, linewidth=0.3, edgecolor="0.35")
    ax.add_feature(cfeature.BORDERS, linewidth=0.2, edgecolor="0.6")
    mesh = ax.pcolormesh(lon, lat, data, cmap=cmap, norm=norm,
                         transform=ccrs.PlateCarree(), shading="auto", rasterized=True)
    ax.set_title(title, fontsize=9)
    return mesh


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--root", type=Path, default=Path("outputs/water_use/sectors/v1.1.0_20260818"))
    p.add_argument("--gwfrac", type=Path, default=Path("outputs/water_use/gwfrac/v1.1.0_20260818"))
    p.add_argument("--livestock", type=Path, default=Path("outputs/water_use/livestock/v1.1.0_20260818"))
    p.add_argument("--year", type=int, default=2014)
    p.add_argument("--domain", type=Path,
                   default=Path("/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_domain_nogl.nc"))
    p.add_argument("--outdir", type=Path, default=Path("figures/water_use/sectors"))
    p.add_argument("--legacy-root", type=Path, default=DEFAULT_LEGACY_ROOT,
                   help="root of the legacy forcing tree used for the comparison panels")
    p.add_argument("--version", default="v1.1.0_20260818")
    args = p.parse_args()
    args.outdir.mkdir(parents=True, exist_ok=True)

    dom = xr.open_dataset(args.domain)
    lat, lon = dom["lat"].values, dom["lon"].values
    area, active = dom["area"].values, np.isfinite(dom["mask"].values)
    figures = []

    def read(path, var):
        a = xr.open_dataset(path, decode_times=False)[var].values
        a = a[0] if a.ndim == 3 else a
        return np.where(np.isfinite(a) & (a != -9999), a, np.nan)

    demand = {
        "domestic": read(args.root / f"histsoc/domestic/demand/domestic_demand_5min_{args.year}.nc", "demand"),
        "industrial": read(args.root / f"histsoc/industrial/demand/industrial_demand_5min_{args.year}.nc", "demand"),
        "livestock": read(args.livestock / f"demand/livestock_demand_5min_{args.year}.nc", "demand"),
    }
    demand["non_irrigation_total"] = np.nansum(np.stack(list(demand.values())), axis=0)
    demand["non_irrigation_total"][~active] = np.nan

    norm = LogNorm(vmin=1e-5, vmax=20.0)
    for name, field in demand.items():
        for region, extent in REGIONS.items():
            slon, slat, sf = sub(lon, lat, field, extent)
            if np.all(np.isnan(sf)):
                continue
            fig = plt.figure(figsize=(11, 5.2) if region == "global" else (7.2, 6.0))
            ax = plt.axes(projection=ccrs.PlateCarree())
            mesh = panel(ax, slon, slat, sf, extent, "YlGnBu", norm,
                         f"{name} water demand {args.year} (mm/day)\n{region} | {args.version}")
            plt.colorbar(mesh, ax=ax, shrink=0.8, pad=0.02, extend="both")
            out = args.outdir / f"wateruse_{name}_demand_{args.year}_{region}_qa_{args.version}.png"
            fig.savefig(out, dpi=150, bbox_inches="tight"); plt.close(fig)
            figures.append(str(out))

    # gwfrac maps
    for sector in ("domestic", "industrial", "livestock"):
        field = read(args.gwfrac / f"{sector}/{sector}_gwfrac_5min_{args.year}.nc", "groundwater_fraction")
        for region in ("global", "indus", "north_china_plain", "high_plains"):
            slon, slat, sf = sub(lon, lat, field, REGIONS[region])
            fig = plt.figure(figsize=(11, 5.2) if region == "global" else (7.2, 6.0))
            ax = plt.axes(projection=ccrs.PlateCarree())
            mesh = panel(ax, slon, slat, sf, REGIONS[region], "viridis", plt.Normalize(0, 1),
                         f"{sector} groundwater fraction\n{region} | {args.version}")
            plt.colorbar(mesh, ax=ax, shrink=0.8, pad=0.02)
            out = args.outdir / f"wateruse_{sector}_gwfrac_{region}_qa_{args.version}.png"
            fig.savefig(out, dpi=150, bbox_inches="tight"); plt.close(fig)
            figures.append(str(out))

    # legacy comparison
    for sector, tpl in LEGACY_RELPATH.items():
        legacy_path = args.legacy_root / tpl.format(year=args.year)
        if not legacy_path.exists():
            continue
        legacy = read(legacy_path, "demand")
        for region in ("global", "indus", "north_china_plain", "western_europe", "nile"):
            slon, slat, snew = sub(lon, lat, demand[sector], REGIONS[region])
            _, _, sold = sub(lon, lat, legacy, REGIONS[region])
            fig, axes = plt.subplots(1, 3, figsize=(16, 4.6), subplot_kw={"projection": ccrs.PlateCarree()})
            panel(axes[0], slon, slat, sold, REGIONS[region], "YlGnBu", norm, "legacy (Marin)")
            panel(axes[1], slon, slat, snew, REGIONS[region], "YlGnBu", norm, "rebuilt")
            diff = np.nan_to_num(snew) - np.nan_to_num(sold)
            lim = max(float(np.nanpercentile(np.abs(diff), 99)), 1e-6)
            mesh = panel(axes[2], slon, slat, diff, REGIONS[region], "RdBu_r",
                         TwoSlopeNorm(0.0, -lim, lim), "rebuilt - legacy")
            fig.suptitle(f"{sector} demand {args.year} (mm/day) — {region} | {args.version}")
            plt.colorbar(mesh, ax=axes, shrink=0.75, pad=0.02, extend="both")
            out = args.outdir / f"wateruse_{sector}_demand_{args.year}_{region}_legacy_comparison_{args.version}.png"
            fig.savefig(out, dpi=150, bbox_inches="tight"); plt.close(fig)
            figures.append(str(out))

    # global time series across the seam, all sectors and scenarios
    def total(path, var="demand"):
        a = read(path, var)
        return float(np.nansum(np.where(np.isfinite(a), a, 0.0) * area * active)) * 1e-3 * 365 / 1e9

    series = {}
    for sector in ("domestic", "industrial"):
        hist = {y: total(args.root / f"histsoc/{sector}/demand/{sector}_demand_5min_{y}.nc")
                for y in range(1979, 2022)}
        series[f"{sector}_histsoc"] = hist
        for scen in ("ssp126", "ssp370"):
            series[f"{sector}_{scen}"] = {
                y: total(args.root / f"{scen}/{sector}/demand/{sector}_demand_5min_{y}.nc")
                for y in range(2022, 2101, 2)}
    series["livestock"] = {y: total(args.livestock / f"demand/livestock_demand_5min_{y}.nc")
                           for y in range(1979, 2101, 2)}

    fig, ax = plt.subplots(figsize=(10, 5))
    styles = {"domestic": "tab:blue", "industrial": "tab:red", "livestock": "tab:green"}
    for key, data in series.items():
        sector = key.split("_")[0]
        ls = "-" if "histsoc" in key or key == "livestock" else ("--" if "126" in key else ":")
        ax.plot(list(data), list(data.values()), color=styles[sector], ls=ls, lw=1.6,
                label=key.replace("_", " "))
    ax.axvline(2021.5, color="0.6", lw=0.9)
    ax.annotate("histsoc / SSP seam", (2021.5, ax.get_ylim()[1] * 0.95), fontsize=8,
                rotation=90, ha="right", va="top", color="0.4")
    ax.set_xlabel("year"); ax.set_ylabel("global demand (km$^3$/yr)")
    ax.set_title(f"Global non-irrigation water demand by sector | {args.version}")
    ax.legend(fontsize=7, ncol=2); ax.grid(alpha=0.3)
    out = args.outdir / f"wateruse_global_timeseries_{args.version}.png"
    fig.savefig(out, dpi=150, bbox_inches="tight"); plt.close(fig)
    figures.append(str(out))
    (args.outdir / f"global_timeseries_{args.version}.json").write_text(
        json.dumps({k: {str(y): round(v, 3) for y, v in d.items()} for k, d in series.items()}, indent=2))

    (args.outdir / f"figure_manifest_{args.version}.json").write_text(
        json.dumps({"version": args.version, "year": args.year, "figures": figures}, indent=2))
    print(f"{len(figures)} figures -> {args.outdir}", flush=True)


if __name__ == "__main__":
    main()
