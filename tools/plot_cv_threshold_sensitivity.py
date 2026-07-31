#!/usr/bin/env python3
"""Plot the spatial loss of vegetation tiles under candidate Cv thresholds."""

from __future__ import annotations
import argparse
from pathlib import Path
import cartopy.crs as ccrs
import matplotlib.pyplot as plt
import netCDF4
import numpy as np


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--input", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--stride", type=int, default=4)
    a = p.parse_args()
    with netCDF4.Dataset(a.input) as ds:
        thresholds = np.asarray(ds["threshold"][:])
        lat = np.asarray(ds["lat"][::a.stride])
        lon = np.asarray(ds["lon"][::a.stride])
        baseline = np.asarray(ds["maximum_annual_nveg"][0, ::a.stride, ::a.stride])
        selected = [2, 3, 4]
        losses = [baseline - np.asarray(ds["maximum_annual_nveg"][i, ::a.stride, ::a.stride]) for i in selected]
    fig, axes = plt.subplots(1, 3, figsize=(16, 4.8),
        subplot_kw={"projection": ccrs.Robinson()}, constrained_layout=True)
    mesh = None
    for ax, loss, i in zip(axes, losses, selected):
        shown = np.ma.masked_where(loss == 0, loss)
        mesh = ax.pcolormesh(lon, lat, shown, transform=ccrs.PlateCarree(),
            shading="auto", cmap="magma", vmin=0, vmax=max(1, max(x.max() for x in losses)))
        ax.coastlines(resolution="110m", linewidth=.4); ax.set_global()
        ax.set_title(f"Cv > {thresholds[i]:g}: maximum annual nveg loss")
    fig.colorbar(mesh, ax=axes, orientation="horizontal", shrink=.55, pad=.05,
                 label="Number of vegetation classes removed relative to Cv > 0")
    a.output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(a.output, dpi=180, bbox_inches="tight"); plt.close(fig)

if __name__ == "__main__": main()
