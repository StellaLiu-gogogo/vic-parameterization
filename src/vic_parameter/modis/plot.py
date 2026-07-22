"""Cartopy diagnostics for MODIS aggregation."""

from __future__ import annotations

from pathlib import Path

import cartopy.crs as ccrs
import matplotlib.pyplot as plt
import numpy as np
import xarray as xr


def plot_land_cover_diagnostics(dataset: xr.Dataset, destination: str | Path) -> Path:
    destination = Path(destination).resolve()
    if destination.exists():
        raise FileExistsError(f"Refusing to overwrite diagnostic: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    projection = ccrs.PlateCarree()
    figure, axes = plt.subplots(
        1, 3, figsize=(17, 5), subplot_kw={"projection": projection}, constrained_layout=True
    )
    lon = dataset.lon.values
    lat = dataset.lat.values
    dominant = dataset.dominant_class.where(dataset.valid_fraction > 0)
    coverage = dataset.valid_fraction
    closure = dataset.class_fraction.sum("land_cover_class") - dataset.valid_fraction
    panels = [
        (dominant, "Dominant LC_Type2", "tab20", 0, 15),
        (coverage, "Valid land-cover area fraction", "viridis", 0, 1),
        (closure, "Fraction closure error", "coolwarm", -1e-6, 1e-6),
    ]
    for axis, (data, title, cmap, vmin, vmax) in zip(axes, panels):
        mesh = axis.pcolormesh(
            lon, lat, data, transform=projection, shading="nearest", cmap=cmap, vmin=vmin, vmax=vmax
        )
        axis.coastlines(resolution="110m", linewidth=0.6)
        axis.set_extent([lon.min(), lon.max(), lat.min(), lat.max()], crs=projection)
        axis.set_title(title)
        figure.colorbar(mesh, ax=axis, shrink=0.75)
    figure.suptitle(
        f"{dataset.attrs.get('title', 'MCD12Q1 aggregation')}; "
        f"oversample={dataset.attrs['oversample']}"
    )
    figure.savefig(destination, dpi=180)
    plt.close(figure)
    return destination


def plot_method_comparison(
    candidate: xr.Dataset, legacy: xr.Dataset, destination: str | Path
) -> Path:
    destination = Path(destination).resolve()
    if destination.exists():
        raise FileExistsError(f"Refusing to overwrite diagnostic: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    candidate, legacy = xr.align(candidate, legacy, join="exact")
    active = (candidate.valid_fraction > 0) | (legacy.valid_fraction > 0)
    mismatch = (candidate.dominant_class != legacy.dominant_class).where(active)
    l1 = abs(candidate.class_fraction - legacy.class_fraction).sum("land_cover_class").where(active)
    coverage = (candidate.valid_fraction - legacy.valid_fraction).where(active)
    projection = ccrs.PlateCarree()
    figure, axes = plt.subplots(
        1, 3, figsize=(17, 5), subplot_kw={"projection": projection}, constrained_layout=True
    )
    panels = [
        (mismatch, "Dominant-class mismatch", "Reds", 0, 1),
        (l1, "Class-fraction L1 difference", "magma", 0, float(l1.max())),
        (coverage, "Valid fraction: new - legacy", "coolwarm", -0.25, 0.25),
    ]
    for axis, (data, title, cmap, vmin, vmax) in zip(axes, panels):
        mesh = axis.pcolormesh(
            candidate.lon,
            candidate.lat,
            data,
            transform=projection,
            shading="nearest",
            cmap=cmap,
            vmin=vmin,
            vmax=vmax,
        )
        axis.coastlines(resolution="110m", linewidth=0.6)
        axis.set_extent(
            [candidate.lon.min(), candidate.lon.max(), candidate.lat.min(), candidate.lat.max()],
            crs=projection,
        )
        axis.set_title(title)
        figure.colorbar(mesh, ax=axis, shrink=0.75)
    figure.suptitle("Projection-aware aggregation versus legacy centre assignment")
    figure.savefig(destination, dpi=180)
    plt.close(figure)
    return destination
