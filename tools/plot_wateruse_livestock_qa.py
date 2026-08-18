#!/usr/bin/env python3
"""QA figures for the rebuilt livestock water demand product."""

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
from matplotlib.colors import LogNorm

REGIONS = {
    "global": (-180, 180, -56, 84),
    "indus": (66, 82, 23, 37),
    "ganges_brahmaputra": (73, 97, 21, 32),
    "north_china_plain": (112, 122, 32, 41),
    "high_plains": (-104, -96, 32, 44),
    "sahel": (-18, 40, 8, 20),
    "murray_darling": (138, 153, -38, -25),
    "western_europe": (-6, 12, 42, 54),
}


def panel(ax, lon, lat, data, extent, norm, title, cmap="YlGnBu"):
    ax.set_extent(extent, crs=ccrs.PlateCarree())
    ax.add_feature(cfeature.COASTLINE, linewidth=0.3, edgecolor="0.35")
    ax.add_feature(cfeature.BORDERS, linewidth=0.2, edgecolor="0.6")
    mesh = ax.pcolormesh(lon, lat, data, cmap=cmap, norm=norm,
                         transform=ccrs.PlateCarree(), shading="auto", rasterized=True)
    ax.set_title(title, fontsize=9)
    return mesh


def subset(lon, lat, field, extent):
    x0, x1, y0, y1 = extent
    xi = np.nonzero((lon >= x0) & (lon <= x1))[0]
    yi = np.nonzero((lat >= y0) & (lat <= y1))[0]
    return lon[xi], lat[yi], field[np.ix_(yi, xi)]


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--dir", type=Path, default=Path("work/water_use/livestock"))
    p.add_argument("--year", type=int, default=2015)
    p.add_argument("--legacy", type=Path,
                   default=Path("/lustre/backup/WUR/ESG/marin052/vic_global/historic_ssp370_humanimpacted/forcing/wateruse/livestock/demand"))
    p.add_argument("--domain", type=Path,
                   default=Path("/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_domain_nogl.nc"))
    p.add_argument("--outdir", type=Path, default=Path("figures/water_use/livestock"))
    p.add_argument("--version", default="candidate_v1")
    args = p.parse_args()
    args.outdir.mkdir(parents=True, exist_ok=True)

    ds = xr.open_dataset(args.dir / f"livestock_demand_5min_{args.year}.nc")
    lon, lat = ds["lon"].values, ds["lat"].values
    new = ds["demand"].values.astype(float)
    dom = xr.open_dataset(args.domain)
    area, active = dom["area"].values, np.isfinite(dom["mask"].values)

    legacy = None
    lp = args.legacy / f"livestock_demand_{args.year}.nc"
    if lp.exists():
        lv = xr.open_dataset(lp, decode_times=False)["demand"].values
        lv = np.where(lv == -9999, np.nan, lv)
        legacy = np.nanmean(lv, axis=0) if lv.ndim == 3 else lv

    norm = LogNorm(vmin=1e-5, vmax=max(np.nanmax(new), 1e-4))
    figures = []
    for region, extent in REGIONS.items():
        slon, slat, snew = subset(lon, lat, new, extent)
        if legacy is None:
            fig = plt.figure(figsize=(11, 5.2) if region == "global" else (7.2, 6.0))
            ax = plt.axes(projection=ccrs.PlateCarree())
            mesh = panel(ax, slon, slat, snew, extent, norm,
                         f"Livestock water demand {args.year} (mm/day)\n{region} | {args.version}")
            plt.colorbar(mesh, ax=ax, shrink=0.8, pad=0.02, extend="both")
        else:
            _, _, sold = subset(lon, lat, legacy, extent)
            fig, axes = plt.subplots(1, 3, figsize=(16, 4.6),
                                     subplot_kw={"projection": ccrs.PlateCarree()})
            panel(axes[0], slon, slat, sold, extent, norm, "legacy (Marin)")
            panel(axes[1], slon, slat, snew, extent, norm, "rebuilt (FAOSTAT + CH2003 + GLW4)")
            diff = np.nan_to_num(snew) - np.nan_to_num(sold)
            lim = np.nanpercentile(np.abs(diff[np.isfinite(diff)]), 99) or 1e-4
            mesh = panel(axes[2], slon, slat, diff, extent,
                         plt.Normalize(-lim, lim), "rebuilt - legacy", cmap="RdBu_r")
            fig.suptitle(f"Livestock water demand {args.year} (mm/day) — {region} | {args.version}")
            plt.colorbar(mesh, ax=axes, shrink=0.75, pad=0.02, extend="both")
        out = args.outdir / f"wateruse_livestock_demand_{args.year}_{region}_qa_{args.version}.png"
        fig.savefig(out, dpi=150, bbox_inches="tight")
        plt.close(fig)
        figures.append(str(out))

    # global time series, rebuilt vs legacy
    years, totals = [], []
    for path in sorted(args.dir.glob("livestock_demand_5min_*.nc")):
        year = int(path.stem.split("_")[-1])
        v = xr.open_dataset(path)["demand"].values.astype(float)
        v = np.where(np.isfinite(v), v, 0.0)
        years.append(year)
        totals.append((v * area * active).sum() * 1e-3 * 365 / 1e9)
    if years:
        fig, ax = plt.subplots(figsize=(9, 4.5))
        ax.plot(years, totals, lw=1.8, label="rebuilt (FAOSTAT x CH2003)")
        ax.axhline(28.7, ls="--", c="0.5", label="legacy historic (constant 28.7)")
        ax.axhline(56.5, ls=":", c="0.5", label="legacy future (constant 56.5)")
        ax.axvline(2021, c="0.75", lw=0.8)
        ax.annotate("stocks held at 2021", (2021, min(totals)), fontsize=8,
                    rotation=90, va="bottom", ha="right", color="0.4")
        ax.set_xlabel("year"); ax.set_ylabel("global livestock water demand (km$^3$/yr)")
        ax.set_title(f"Global livestock drinking + service water | {args.version}")
        ax.legend(fontsize=8); ax.grid(alpha=0.3)
        out = args.outdir / f"wateruse_livestock_global_timeseries_{args.version}.png"
        fig.savefig(out, dpi=150, bbox_inches="tight"); plt.close(fig)
        figures.append(str(out))
        (args.outdir / f"global_timeseries_{args.version}.json").write_text(
            json.dumps({"year": years, "km3_per_year": [round(t, 4) for t in totals]}, indent=2))

    print(f"{len(figures)} figures -> {args.outdir}", flush=True)


if __name__ == "__main__":
    main()
