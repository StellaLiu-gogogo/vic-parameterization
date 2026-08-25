#!/usr/bin/env python3
"""Map the links that decomposition v1.1.0 cannot honour.

Each dropped link is drawn as a segment from the demanding cell to the supplier
(water use) or from the servicing cell to the reservoir (dams). What matters is
whether the losses cluster somewhere that would bias a region's water balance,
so the figure carries coastlines, national borders and major rivers for
orientation, plus a density panel.
"""
import json
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import cartopy.crs as ccrs
import cartopy.feature as cfeature
from matplotlib.collections import LineCollection

P = "/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter"
MAN = P + "/outputs/decomposition/v1.1.0_20260825/dropped_links_manifest_v1.1.0_20260825.json"
OUT = "/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/diagnostics/decomposition/dropped_links_v1.1.0_20260825.png"

with open(MAN) as fh:
    man = json.load(fh)
rec = man["lost_links"]
summ = man["summary"]

wu = [r for r in rec if r["kind"] == "wateruse"]
dam = [r for r in rec if r["kind"] == "dam"]
print(f"water-use lost {len(wu):,}   dam lost {len(dam):,}")

fig = plt.figure(figsize=(16, 13))
proj = ccrs.Robinson(central_longitude=0)


def basemap(ax, title):
    ax.set_global()
    ax.add_feature(cfeature.LAND.with_scale("110m"),
                   facecolor="#f4f2ee", edgecolor="none", zorder=0)
    ax.add_feature(cfeature.OCEAN.with_scale("110m"),
                   facecolor="#dce7ef", edgecolor="none", zorder=0)
    ax.add_feature(cfeature.RIVERS.with_scale("50m"),
                   edgecolor="#7ba7c7", linewidth=0.45, zorder=1)
    ax.add_feature(cfeature.LAKES.with_scale("50m"),
                   facecolor="#dce7ef", edgecolor="#7ba7c7",
                   linewidth=0.3, zorder=1)
    ax.add_feature(cfeature.BORDERS.with_scale("50m"),
                   edgecolor="#9a9a9a", linewidth=0.35, zorder=2)
    ax.add_feature(cfeature.COASTLINE.with_scale("50m"),
                   edgecolor="#5a5a5a", linewidth=0.5, zorder=2)
    ax.gridlines(linewidth=0.25, color="#bbbbbb", alpha=0.6)
    ax.set_title(title, fontsize=13, pad=8)


def seglines(ax, recs, color, lw, alpha):
    if not recs:
        return
    segs = [[(r["demander_lon"], r["demander_lat"]),
             (r["supplier_lon"], r["supplier_lat"])] for r in recs]
    ax.add_collection(LineCollection(
        segs, colors=color, linewidths=lw, alpha=alpha,
        transform=ccrs.Geodetic(), zorder=4))


# --- panel 1: both kinds, as links -----------------------------------------
ax1 = fig.add_subplot(2, 1, 1, projection=proj)
basemap(ax1, "Links that decomposition v1.1.0 cannot honour "
             "(cap 69,678 = largest routing basin)")
seglines(ax1, wu, "#c0392b", 0.35, 0.30)
seglines(ax1, dam, "#1f6f3f", 0.9, 0.85)
h = [plt.Line2D([], [], color="#c0392b", lw=1.6,
                label=f"water-use remote withdrawal  n={len(wu):,}"
                      f"  ({summ['wateruse_lost_pct']}% of {summ['wateruse_links']:,})"),
     plt.Line2D([], [], color="#1f6f3f", lw=1.6,
                label=f"dam service  n={len(dam):,}"
                      f"  ({summ['dam_lost_pct']}% of {summ['dam_service_links']:,})")]
ax1.legend(handles=h, loc="lower left", fontsize=10, framealpha=0.92)

# --- panel 2: density of affected demanding cells --------------------------
ax2 = fig.add_subplot(2, 1, 2, projection=proj)
basemap(ax2, "Density of affected cells (1° bins, demanding / servicing side)")
lons = np.array([r["demander_lon"] for r in rec])
lats = np.array([r["demander_lat"] for r in rec])
lon_e = np.arange(-180, 181, 1.0)
lat_e = np.arange(-90, 91, 1.0)
H, _, _ = np.histogram2d(lons, lats, bins=[lon_e, lat_e])
H = np.ma.masked_where(H == 0, H).T
pc = ax2.pcolormesh(lon_e, lat_e, H, transform=ccrs.PlateCarree(),
                    cmap="YlOrRd", shading="auto",
                    norm=matplotlib.colors.LogNorm(vmin=1, vmax=max(H.max(), 2)),
                    zorder=3)
cb = fig.colorbar(pc, ax=ax2, orientation="horizontal", pad=0.03,
                  fraction=0.045, extend="max")
cb.set_label("dropped links per 1° cell (log scale)", fontsize=10)

fig.suptitle(
    "VIC global 5′ — water-use and dam links lost to the decomposition size cap\n"
    f"{len(rec):,} links total · {summ['max_usable_ntasks']} usable ranks retained · "
    "removing the cap would honour all links but leave only 5.88 ranks",
    fontsize=14, y=0.975)
fig.subplots_adjust(top=0.91, hspace=0.10, left=0.03, right=0.97, bottom=0.04)
import os
os.makedirs(os.path.dirname(OUT), exist_ok=True)
fig.savefig(OUT, dpi=150, bbox_inches="tight", facecolor="white")
print("wrote", OUT)

# --- textual summary of clustering -----------------------------------------
top = np.dstack(np.unravel_index(np.argsort(H.filled(0).ravel())[::-1][:8],
                                 H.shape))[0]
print("\nhottest 1-degree bins:")
for r, c in top:
    n = H[r, c]
    if n is np.ma.masked or n == 0:
        continue
    print(f"  lat {lat_e[r]:+6.1f}  lon {lon_e[c]:+7.1f}   {int(n)} links")
