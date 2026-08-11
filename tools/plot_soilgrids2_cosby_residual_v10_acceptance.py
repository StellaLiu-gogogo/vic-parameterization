#!/usr/bin/env python3
"""Create the final Cartopy acceptance package for the v10 global soil candidate."""

from __future__ import annotations

from argparse import ArgumentParser
import json
import os
from pathlib import Path

import cartopy.crs as ccrs
from matplotlib.colors import BoundaryNorm, ListedColormap
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from netCDF4 import Dataset
import numpy as np


VARIABLES_3D = {
    "depth": ("Soil layer depth", "m"),
    "porosity": ("Porosity", "m3 m-3"),
    "Ksat": ("Saturated hydraulic conductivity", "mm day-1"),
    "expt": ("VIC Campbell exponent", "1"),
    "bubble": ("Bubbling pressure", "cm"),
    "bulk_density": ("Bulk density", "kg m-3"),
    "soil_density": ("Soil particle density", "kg m-3"),
    "quartz": ("Quartz fraction", "1"),
    "Wpwp_FRACT": ("Wilting fraction", "1"),
    "Wcr_FRACT": ("Critical moisture fraction", "1"),
    "Wfc_FRACT": ("Field-capacity fraction", "1"),
    "resid_moist": ("Residual moisture", "m3 m-3"),
    "max_moist": ("Maximum soil water storage", "mm"),
    "init_moist": ("Initial soil water storage", "mm"),
}
VARIABLES_2D = {
    "Ds": ("Baseflow Ds file field", "option-dependent"),
    "Dsmax": ("Baseflow Dsmax file field", "option-dependent"),
    "Ws": ("Baseflow Ws file field", "option-dependent"),
    "c": ("Baseflow c file field", "option-dependent"),
}
SOURCE_LABELS = (
    "inactive", "SoilGrids2", "FAO/WISE direct", "FAO/WISE nearest",
    "Nijssen parent", "climate-band default",
)
SOURCE_COLORS = ("#e7e4dc", "#0b5d75", "#4f8f5b", "#e5b94e", "#d26945", "#8a4f7d")
REGIONS = {
    "amazon": (-82, -45, -22, 12),
    "sahara_sahel": (-18, 42, 5, 34),
    "himalaya": (65, 105, 20, 42),
    "maritime_se_asia": (90, 180, -15, 25),
    "arctic_islands": (-180, 180, 58, 84),
}
REFERENCE_LABEL = "Nauta MPR prior (assembled 2025-04)"


def read_values(dataset: Dataset, name: str) -> np.ndarray:
    if name == "porosity":
        bulk = read_values(dataset, "bulk_density")
        density = read_values(dataset, "soil_density")
        return 1.0 - bulk / density
    values = np.ma.asarray(dataset.variables[name][:], dtype=np.float64)
    return np.asarray(values.filled(np.nan), dtype=np.float64)


def read_reference_values(dataset: Dataset, name: str) -> np.ndarray:
    if name == "max_moist":
        # The assembled reference mislabeled volumetric porosity as max_moist.
        # Reconstruct the image-driver runtime quantity instead of comparing units.
        return read_values(dataset, "depth") * read_values(dataset, "porosity") * 1000.0
    return read_values(dataset, name)


def masked(values: np.ndarray, active2: np.ndarray) -> np.ndarray:
    active = np.broadcast_to(active2, values.shape) if values.ndim == 3 else active2
    return np.where(active, values, np.nan)


def finite_percentiles(values: np.ndarray, percentiles=(2, 50, 98)) -> list[float | None]:
    selected = values[np.isfinite(values)]
    if not selected.size:
        return [None for _ in percentiles]
    return [float(value) for value in np.percentile(selected, percentiles)]


def limits(values: np.ndarray, symmetric: bool = False) -> tuple[float, float]:
    selected = values[np.isfinite(values)]
    if not selected.size:
        return (0.0, 1.0)
    if symmetric:
        bound = float(np.percentile(np.abs(selected), 98))
        return (-bound if bound else -1.0, bound if bound else 1.0)
    low, high = np.percentile(selected, (2, 98))
    if low == high:
        return (float(low - 0.5), float(high + 0.5))
    return (float(low), float(high))


def map_panel(ax, lon, lat, values, title, cmap, value_limits, extent=None):
    mesh = ax.pcolormesh(
        lon[::2], lat[::2], values[::2, ::2], shading="nearest", cmap=cmap,
        vmin=value_limits[0], vmax=value_limits[1], transform=ccrs.PlateCarree(),
    )
    ax.set_extent(extent or (-180, 180, -56, 84), crs=ccrs.PlateCarree())
    ax.coastlines(linewidth=0.3, color="#3a3a3a")
    ax.set_title(title, fontsize=9)
    return mesh


def atomic_figure(fig, path: Path, dpi=180):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = Path(str(path) + ".partial")
    fig.savefig(temporary, dpi=dpi, format="png", bbox_inches="tight")
    os.replace(temporary, path)
    plt.close(fig)


def plot_global_atlas(name, title, unit, lon, lat, candidate, difference, output_dir):
    transformed = np.log10(candidate) if name == "Ksat" else candidate
    transformed_difference = difference
    display_unit = "log10(mm day-1)" if name == "Ksat" else unit
    value_limits = limits(transformed)
    difference_limits = limits(transformed_difference, symmetric=True)
    fig, axes = plt.subplots(
        3, 2, figsize=(15, 12), subplot_kw={"projection": ccrs.Robinson()},
        constrained_layout=True,
    )
    for layer in range(3):
        left = map_panel(
            axes[layer, 0], lon, lat, transformed[layer],
            f"{title}, layer {layer + 1}", "viridis", value_limits,
        )
        right = map_panel(
            axes[layer, 1], lon, lat, transformed_difference[layer],
            f"v10 minus {REFERENCE_LABEL}, layer {layer + 1}", "RdBu_r", difference_limits,
        )
    fig.colorbar(left, ax=axes[:, 0], orientation="horizontal", shrink=0.78, pad=0.03, label=display_unit)
    fig.colorbar(right, ax=axes[:, 1], orientation="horizontal", shrink=0.78, pad=0.03, label=f"difference ({display_unit})")
    fig.suptitle(f"{title}: global values and {REFERENCE_LABEL} differences", fontsize=14)
    atomic_figure(fig, output_dir / f"global_{name}_values_and_differences.png")


def plot_distribution_atlas(name, title, unit, lat, candidate, legacy, active2, output_dir):
    left = np.log10(candidate) if name == "Ksat" else candidate
    right = np.log10(legacy) if name == "Ksat" else legacy
    display_unit = "log10(mm day-1)" if name == "Ksat" else unit
    value_limits = limits(np.concatenate((left[np.isfinite(left)], right[np.isfinite(right)])))
    fig, axes = plt.subplots(3, 2, figsize=(14, 11), constrained_layout=True)
    for layer in range(3):
        sample_new = left[layer][active2][::20]
        sample_old = right[layer][active2][::20]
        bins = np.linspace(value_limits[0], value_limits[1], 60)
        axes[layer, 0].hist(sample_old[np.isfinite(sample_old)], bins=bins, density=True, alpha=0.45, label=REFERENCE_LABEL, color="#9b7653")
        axes[layer, 0].hist(sample_new[np.isfinite(sample_new)], bins=bins, density=True, alpha=0.55, label="v10", color="#176b87")
        axes[layer, 0].set(title=f"Layer {layer + 1} distribution", xlabel=display_unit, ylabel="density")
        axes[layer, 0].legend(frameon=False)
        zonal_new = np.nanmedian(left[layer], axis=1)
        zonal_old = np.nanmedian(right[layer], axis=1)
        axes[layer, 1].plot(lat, zonal_old, color="#9b7653", linewidth=1.0, label=REFERENCE_LABEL)
        axes[layer, 1].plot(lat, zonal_new, color="#176b87", linewidth=1.2, label="v10")
        axes[layer, 1].set(title=f"Layer {layer + 1} zonal median", xlabel="latitude", ylabel=display_unit, xlim=(-56, 84))
        axes[layer, 1].grid(alpha=0.2)
    fig.suptitle(f"{title}: distributions and latitude statistics", fontsize=14)
    atomic_figure(fig, output_dir / f"distribution_{name}_histogram_and_zonal.png")


def plot_baseflow(lon, lat, candidate, legacy, output_dir):
    for mode, source in (("values", candidate), ("difference", None)):
        fig, axes = plt.subplots(2, 2, figsize=(15, 8.5), subplot_kw={"projection": ccrs.Robinson()}, constrained_layout=True)
        for ax, (name, (title, unit)) in zip(axes.ravel(), VARIABLES_2D.items()):
            values = candidate[name] if mode == "values" else candidate[name] - legacy[name]
            value_limits = limits(values, symmetric=mode == "difference")
            mesh = map_panel(ax, lon, lat, values, f"{title} ({unit})", "viridis" if mode == "values" else "RdBu_r", value_limits)
            fig.colorbar(mesh, ax=ax, orientation="horizontal", shrink=0.72, pad=0.03)
        fig.suptitle(f"Baseflow compatibility fields: {mode}", fontsize=14)
        atomic_figure(fig, output_dir / f"global_baseflow_{mode}.png")


def plot_provenance(dataset, lon, lat, active2, output_dir):
    raw_flags = read_values(dataset, "soil_parameter_source_flag")
    flags = np.where(np.isfinite(raw_flags), raw_flags, 0).astype(np.uint8)
    worst = flags.max(axis=0)
    worst[~active2] = 0
    cmap = ListedColormap(SOURCE_COLORS)
    norm = BoundaryNorm(np.arange(-0.5, 6.5), cmap.N)
    fig = plt.figure(figsize=(15, 7), constrained_layout=True)
    ax = fig.add_subplot(1, 1, 1, projection=ccrs.Robinson())
    mesh = ax.pcolormesh(lon[::2], lat[::2], worst[::2, ::2], cmap=cmap, norm=norm, shading="nearest", transform=ccrs.PlateCarree())
    ax.set_global(); ax.coastlines(linewidth=0.3); ax.set_title("Worst soil parameter source across three layers")
    colorbar = fig.colorbar(mesh, ax=ax, orientation="horizontal", pad=0.03, ticks=range(6), shrink=0.82)
    colorbar.ax.set_xticklabels(SOURCE_LABELS, rotation=18, ha="right")
    atomic_figure(fig, output_dir / "global_parameter_source_provenance.png")

    fractions = [name for name in dataset.variables if name.endswith("_valid_fraction")]
    minimum = np.ones(active2.shape, dtype=np.float64)
    for name in fractions:
        values = read_values(dataset, name)
        if values.ndim == 3:
            minimum = np.minimum(minimum, np.nanmin(values, axis=0))
    minimum[~active2] = np.nan
    fig = plt.figure(figsize=(15, 7), constrained_layout=True)
    ax = fig.add_subplot(1, 1, 1, projection=ccrs.Robinson())
    mesh = map_panel(ax, lon, lat, minimum, "Minimum raw-data valid fraction across variables and layers", "magma", (0, 1))
    fig.colorbar(mesh, ax=ax, orientation="horizontal", pad=0.03, shrink=0.82, label="valid fraction")
    atomic_figure(fig, output_dir / "global_minimum_valid_fraction.png")


def plot_constraints(lon, lat, active2, porosity, residual, wp, wcr, wfc, output_dir):
    margins = {
        "theta_wp_minus_residual": np.nanmin(wp * porosity - residual, axis=0),
        "wcr_minus_wp": np.nanmin(wcr - wp, axis=0),
        "wfc_minus_wcr": np.nanmin(wfc - wcr, axis=0),
    }
    fig, axes = plt.subplots(1, 3, figsize=(17, 5.5), subplot_kw={"projection": ccrs.Robinson()}, constrained_layout=True)
    for ax, (name, values) in zip(axes, margins.items()):
        values = np.where(active2, values, np.nan)
        mesh = map_panel(ax, lon, lat, values, name.replace("_", " "), "cividis", limits(values))
        fig.colorbar(mesh, ax=ax, orientation="horizontal", shrink=0.75, pad=0.03, label="fraction")
    fig.suptitle("Minimum physical-constraint margins across layers", fontsize=14)
    atomic_figure(fig, output_dir / "global_physical_constraint_margins.png")


def plot_regions(lon, lat, active2, ksat, depth, residual, output_dir):
    fields = ((np.log10(ksat[0]), "Layer 1 log10 Ksat"), (depth[2], "Layer 3 depth (m)"), (residual[0], "Layer 1 residual moisture"))
    for region, extent in REGIONS.items():
        fig, axes = plt.subplots(1, 3, figsize=(17, 5.2), subplot_kw={"projection": ccrs.PlateCarree()}, constrained_layout=True)
        for ax, (values, title) in zip(axes, fields):
            values = np.where(active2, values, np.nan)
            mesh = map_panel(ax, lon, lat, values, title, "viridis", limits(values), extent)
            fig.colorbar(mesh, ax=ax, orientation="horizontal", shrink=0.72, pad=0.03)
        fig.suptitle(region.replace("_", " ").title(), fontsize=14)
        atomic_figure(fig, output_dir / f"region_{region}.png")


def main():
    parser = ArgumentParser()
    parser.add_argument("candidate", type=Path)
    parser.add_argument("reference_parameters", type=Path)
    parser.add_argument("domain", type=Path)
    parser.add_argument("output_dir", type=Path)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    report = {"schema_version": 2, "variables": {}, "inputs": {"candidate": str(args.candidate.resolve()), "reference_parameters": str(args.reference_parameters.resolve()), "reference_identity": REFERENCE_LABEL, "domain": str(args.domain.resolve())}}
    with Dataset(args.domain) as domain, Dataset(args.candidate) as candidate, Dataset(args.reference_parameters) as legacy:
        lon = np.asarray(domain.variables["lon"][:]); lat = np.asarray(domain.variables["lat"][:])
        active2 = np.asarray(domain.variables["mask"][:] > 0)
        candidate_2d = {}; legacy_2d = {}
        cached = {}
        for name, (title, unit) in VARIABLES_3D.items():
            new = masked(read_values(candidate, name), active2)
            old = masked(read_reference_values(legacy, name), active2)
            difference = np.log10(new) - np.log10(old) if name == "Ksat" else new - old
            plot_global_atlas(name, title, unit, lon, lat, new, difference, args.output_dir)
            plot_distribution_atlas(name, title, unit, lat, new, old, active2, args.output_dir)
            report["variables"][name] = {"v10_percentiles_2_50_98": finite_percentiles(new), "legacy_percentiles_2_50_98": finite_percentiles(old), "difference_percentiles_2_50_98": finite_percentiles(difference), "active_missing_count": int(np.count_nonzero(np.broadcast_to(active2, new.shape) & ~np.isfinite(new)))}
            if name in {"porosity", "Ksat", "depth", "resid_moist", "Wpwp_FRACT", "Wcr_FRACT", "Wfc_FRACT"}:
                cached[name] = new
        for name in VARIABLES_2D:
            candidate_2d[name] = masked(read_values(candidate, name), active2)
            legacy_2d[name] = masked(read_values(legacy, name), active2)
        plot_baseflow(lon, lat, candidate_2d, legacy_2d, args.output_dir)
        plot_provenance(candidate, lon, lat, active2, args.output_dir)
        plot_constraints(lon, lat, active2, cached["porosity"], cached["resid_moist"], cached["Wpwp_FRACT"], cached["Wcr_FRACT"], cached["Wfc_FRACT"], args.output_dir)
        plot_regions(lon, lat, active2, cached["Ksat"], cached["depth"], cached["resid_moist"], args.output_dir)
    report["figure_count"] = len(list(args.output_dir.glob("*.png")))
    temporary = args.output_dir / "acceptance_statistics.json.partial"
    temporary.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    os.replace(temporary, args.output_dir / "acceptance_statistics.json")


if __name__ == "__main__":
    main()
