#!/usr/bin/env python3
"""QA maps for the water-use remote-withdrawal receiving network.

Produces global maps, zoomed maps over the agreed hotspot regions, and a
side-by-side comparison against the legacy network. Figure names follow
``wateruse_<product>_<variable>_<region>_<purpose>_<version>.png``.
"""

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
from matplotlib.colors import BoundaryNorm, LogNorm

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


def panel(ax, lon, lat, data, extent, cmap, norm, title):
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
    p.add_argument("--network", type=Path,
                   default=Path("work/water_use/receiving/vic_global_5min_wateruse_receiving_global_candidate.nc"))
    p.add_argument("--decomposition", type=Path,
                   default=Path("work/water_use/receiving/vic_global_5min_wateruse_decomposition_global_candidate.nc"))
    p.add_argument("--legacy", type=Path,
                   default=Path("/lustre/backup/WUR/ESG/marin052/waterUseParameters/output/waterUseParameters_historic.nc"))
    p.add_argument("--outdir", type=Path, default=Path("figures/water_use/receiving_network"))
    p.add_argument("--version", default="candidate_v1")
    args = p.parse_args()
    args.outdir.mkdir(parents=True, exist_ok=True)

    ds = xr.open_dataset(args.network)
    lon, lat = ds["lon"].values, ds["lat"].values
    nrec = ds["Nreceiving"].values.astype(float)
    recv = ds["receiving"].values
    nsrc = (recv > 0).sum(axis=0).astype(float)
    active = ds["receiving_id"].values > 0
    nrec[~active] = np.nan
    nsrc[~active] = np.nan

    legacy_nsrc = None
    if args.legacy.exists():
        lg = xr.open_dataset(args.legacy, mask_and_scale=False)
        legacy_nsrc = (lg["receiving"].values > 0).sum(axis=0).astype(float)
        legacy_nsrc[~active] = np.nan

    counts = np.arange(0, 8)
    cmap_n = plt.get_cmap("viridis", counts.size)
    norm_n = BoundaryNorm(np.append(counts, counts[-1] + 1) - 0.5, cmap_n.N)

    fields = {
        "sources_per_cell": (nsrc, cmap_n, norm_n, "remote water sources per demanding cell"),
        "Nreceiving": (nrec, plt.get_cmap("magma"), LogNorm(vmin=1, vmax=max(np.nanmax(nrec), 2)),
                       "cells supplied by each source cell"),
    }

    manifest = {"version": args.version, "figures": []}
    for name, (field, cmap, norm, label) in fields.items():
        for region, extent in REGIONS.items():
            slon, slat, sfield = subset(lon, lat, field, extent)
            if np.all(np.isnan(sfield)):
                continue
            fig = plt.figure(figsize=(11, 5.2) if region == "global" else (7.2, 6.0))
            ax = plt.axes(projection=ccrs.PlateCarree())
            mesh = panel(ax, slon, slat, sfield, extent, cmap, norm,
                         f"Water-use receiving network — {label}\nregion: {region} | {args.version}")
            plt.colorbar(mesh, ax=ax, orientation="vertical", shrink=0.8, pad=0.02, extend="max")
            out = args.outdir / f"wateruse_receiving_{name}_{region}_qa_{args.version}.png"
            fig.savefig(out, dpi=160, bbox_inches="tight")
            plt.close(fig)
            manifest["figures"].append(str(out))

    if legacy_nsrc is not None:
        for region, extent in REGIONS.items():
            slon, slat, snew = subset(lon, lat, nsrc, extent)
            _, _, sold = subset(lon, lat, legacy_nsrc, extent)
            if np.all(np.isnan(snew)) and np.all(np.isnan(sold)):
                continue
            fig, axes = plt.subplots(1, 3, figsize=(16, 4.6),
                                     subplot_kw={"projection": ccrs.PlateCarree()})
            panel(axes[0], slon, slat, sold, extent, cmap_n, norm_n, "legacy (Marin/Liu)")
            panel(axes[1], slon, slat, snew, extent, cmap_n, norm_n, "new candidate")
            diff = np.where(np.isnan(snew) & np.isnan(sold), np.nan, np.nan_to_num(snew) - np.nan_to_num(sold))
            mesh = panel(axes[2], slon, slat, diff, extent, plt.get_cmap("RdBu_r"),
                         BoundaryNorm(np.arange(-6.5, 7.5), 256), "new - legacy")
            fig.suptitle(f"Remote water sources per cell — {region} | {args.version}", fontsize=11)
            plt.colorbar(mesh, ax=axes, orientation="vertical", shrink=0.75, pad=0.02, extend="both")
            out = args.outdir / f"wateruse_receiving_sources_{region}_legacy_comparison_{args.version}.png"
            fig.savefig(out, dpi=150, bbox_inches="tight")
            plt.close(fig)
            manifest["figures"].append(str(out))

    if args.decomposition.exists():
        grp = xr.open_dataset(args.decomposition)["basin"].values.astype(float)
        grp[~active] = np.nan
        fig = plt.figure(figsize=(11, 5.2))
        ax = plt.axes(projection=ccrs.PlateCarree())
        mesh = panel(ax, lon, lat, grp % 20, REGIONS["global"], plt.get_cmap("tab20"),
                     BoundaryNorm(np.arange(-0.5, 20.5), 20),
                     f"Water-use aware FILE decomposition groups (mod 20)\n{args.version}")
        plt.colorbar(mesh, ax=ax, orientation="vertical", shrink=0.8, pad=0.02)
        out = args.outdir / f"wateruse_decomposition_groups_global_qa_{args.version}.png"
        fig.savefig(out, dpi=160, bbox_inches="tight")
        plt.close(fig)
        manifest["figures"].append(str(out))

    (args.outdir / f"figure_manifest_{args.version}.json").write_text(json.dumps(manifest, indent=2))
    print(f"{len(manifest['figures'])} figures -> {args.outdir}", flush=True)


if __name__ == "__main__":
    main()
