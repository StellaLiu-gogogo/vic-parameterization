#!/usr/bin/env python3
"""Plot every lat/lon field of a VIC parameter file as Cartopy maps.

The parameter file is large, so this script reads and plots one sliced field at
a time. Multi-dimensional parameters (month, nlayer, veg_class, ...) are
paginated into subplot figures and additionally collected into one PDF per
variable. A CSV index of every figure is written to <output-dir>/tables/.

Usage:
    python tools/plot_vic_parameter_maps.py --param-file X.nc --output-dir DIR

History: written 2026-06 as vic_coupled/Analysis/99_global_param/scripts/
plot_global_params.py to survey the legacy vic_global_5min_params_nogl.nc;
moved here from the vic-coupled-workflow repository on 2026-09-16 with the
hardcoded vic_coupled defaults removed. See
docs/Legacy_global_parameter_maps_20260622.md for the figures it produced.
"""

from __future__ import annotations

import argparse
import csv
import itertools
import math
import os
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.backends.backend_pdf import PdfPages
from netCDF4 import Dataset

import cartopy.crs as ccrs


COORD_VARS = {"lat", "lon", "month", "nlayer", "snow_band", "veg_class", "root_zone"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--param-file", required=True, help="VIC parameter NetCDF (lat/lon grid)")
    parser.add_argument("--output-dir", required=True, help="Directory receiving figures/, pdf/, tables/")
    parser.add_argument("--only", default=None, help="Comma-separated variables to plot")
    parser.add_argument("--skip", default=None, help="Comma-separated variables to skip")
    parser.add_argument("--stride", type=int, default=6, help="Spatial stride for plotting")
    parser.add_argument("--max-subplots", type=int, default=20, help="Subplots per page")
    parser.add_argument("--dpi", type=int, default=170)
    parser.add_argument("--robust", action="store_true", default=True)
    parser.add_argument("--no-robust", dest="robust", action="store_false")
    parser.add_argument("--percentiles", default="2,98")
    parser.add_argument("--coastline-resolution", default="110m")
    return parser.parse_args()


def parse_names(value: str | None) -> set[str] | None:
    if not value:
        return None
    names = {item.strip() for item in value.split(",") if item.strip()}
    return names or None


def variable_names(ds: Dataset, only: set[str] | None, skip: set[str] | None) -> list[str]:
    names = []
    for name, var in ds.variables.items():
        dims = set(var.dimensions)
        if name in COORD_VARS:
            continue
        if not {"lat", "lon"}.issubset(dims):
            continue
        if only is not None and name not in only:
            continue
        if skip is not None and name in skip:
            continue
        names.append(name)
    return names


def dim_values(ds: Dataset, dim: str) -> list[str]:
    if dim in ds.variables:
        vals = np.asarray(ds.variables[dim][:])
        return [str(v.item() if hasattr(v, "item") else v) for v in vals]
    return [str(i) for i in range(len(ds.dimensions[dim]))]


def slice_combinations(ds: Dataset, var) -> list[dict[str, int]]:
    extra_dims = [dim for dim in var.dimensions if dim not in ("lat", "lon")]
    if not extra_dims:
        return [{}]
    ranges = [range(len(ds.dimensions[dim])) for dim in extra_dims]
    return [dict(zip(extra_dims, combo)) for combo in itertools.product(*ranges)]


def slice_label(ds: Dataset, indexer: dict[str, int]) -> str:
    if not indexer:
        return "global"
    parts = []
    for dim, idx in indexer.items():
        vals = dim_values(ds, dim)
        value = vals[idx] if idx < len(vals) else str(idx)
        parts.append(f"{dim}={value}")
    return ", ".join(parts)


def read_2d(ds: Dataset, varname: str, indexer: dict[str, int], stride: int) -> np.ndarray:
    var = ds.variables[varname]
    key = []
    for dim in var.dimensions:
        if dim == "lat" or dim == "lon":
            key.append(slice(None, None, stride))
        else:
            key.append(indexer[dim])
    arr = np.asarray(var[tuple(key)], dtype=np.float64)
    if arr.ndim != 2:
        arr = np.squeeze(arr)
    if var.dimensions[-2:] != ("lat", "lon"):
        dims_after = [dim for dim in var.dimensions if dim in ("lat", "lon")]
        if dims_after == ["lon", "lat"]:
            arr = arr.T

    for attr in ("_FillValue", "missing_value"):
        if hasattr(var, attr):
            fill = getattr(var, attr)
            arr = np.where(arr == fill, np.nan, arr)
    arr = np.where(np.isfinite(arr), arr, np.nan)
    arr = np.where(np.abs(arr) > 1.0e30, np.nan, arr)
    return arr


def load_mask(ds: Dataset, lat_len: int, lon_len: int, stride: int) -> np.ndarray | None:
    if "run_cell" not in ds.variables:
        return None
    mask = np.asarray(ds.variables["run_cell"][::stride, ::stride])
    if mask.shape != (lat_len, lon_len):
        return None
    return mask > 0


def apply_land_mask(varname: str, arr: np.ndarray, mask: np.ndarray | None) -> np.ndarray:
    if mask is None or varname == "run_cell":
        return arr
    return np.where(mask, arr, np.nan)


def color_limits(arrays: list[np.ndarray], robust: bool, percentiles: tuple[float, float]) -> tuple[float, float]:
    finite_arrays = [arr[np.isfinite(arr)].ravel() for arr in arrays if np.any(np.isfinite(arr))]
    if not finite_arrays:
        return 0.0, 1.0
    vals = np.concatenate(finite_arrays)
    if vals.size == 0:
        return 0.0, 1.0
    if robust:
        vmin, vmax = np.nanpercentile(vals, percentiles)
    else:
        vmin, vmax = np.nanmin(vals), np.nanmax(vals)
    if not np.isfinite(vmin) or not np.isfinite(vmax) or vmin == vmax:
        center = float(vals[0])
        delta = abs(center) * 0.01 + 1.0
        return center - delta, center + delta
    return float(vmin), float(vmax)


def setup_axis(ax, extent: tuple[float, float, float, float], resolution: str) -> None:
    ax.set_global()
    ax.set_extent(extent, crs=ccrs.PlateCarree())
    ax.coastlines(resolution=resolution, linewidth=0.45, color="black")
    gl = ax.gridlines(
        crs=ccrs.PlateCarree(),
        draw_labels=True,
        linewidth=0.25,
        color="0.55",
        alpha=0.5,
        linestyle="--",
    )
    gl.top_labels = False
    gl.right_labels = False
    gl.xlabel_style = {"size": 6}
    gl.ylabel_style = {"size": 6}


def plot_page(
    arrays: list[np.ndarray],
    labels: list[str],
    varname: str,
    units: str,
    long_name: str,
    extent: tuple[float, float, float, float],
    output_png: Path,
    pdf: PdfPages | None,
    vmin: float,
    vmax: float,
    dpi: int,
    resolution: str,
) -> None:
    n = len(arrays)
    ncols = min(4, max(1, math.ceil(math.sqrt(n))))
    nrows = math.ceil(n / ncols)
    fig_w = max(8.5, ncols * 4.1)
    fig_h = max(4.8, nrows * 2.8 + 0.8)
    fig, axes = plt.subplots(
        nrows,
        ncols,
        figsize=(fig_w, fig_h),
        subplot_kw={"projection": ccrs.PlateCarree()},
        squeeze=False,
    )
    mappable = None
    for i, ax in enumerate(axes.flat):
        if i >= n:
            ax.set_visible(False)
            continue
        setup_axis(ax, extent, resolution)
        mappable = ax.imshow(
            arrays[i],
            origin="lower",
            extent=extent,
            transform=ccrs.PlateCarree(),
            cmap="viridis",
            vmin=vmin,
            vmax=vmax,
            interpolation="nearest",
        )
        ax.set_title(labels[i], fontsize=8)

    title_bits = [varname]
    if long_name and long_name != varname:
        title_bits.append(long_name)
    fig.suptitle(" - ".join(title_bits), fontsize=13)
    if mappable is not None:
        cbar = fig.colorbar(mappable, ax=axes.ravel().tolist(), orientation="horizontal", pad=0.04, fraction=0.035)
        cbar_label = units if units else varname
        cbar.set_label(cbar_label)
    fig.savefig(output_png, dpi=dpi, bbox_inches="tight")
    if pdf is not None:
        pdf.savefig(fig, bbox_inches="tight")
    plt.close(fig)


def safe_name(text: str) -> str:
    keep = []
    for char in text:
        if char.isalnum() or char in ("-", "_"):
            keep.append(char)
        else:
            keep.append("_")
    return "".join(keep).strip("_")


def main() -> None:
    args = parse_args()
    param_file = Path(args.param_file)
    outdir = Path(args.output_dir)
    figdir = outdir / "figures"
    pdfdir = outdir / "pdf"
    tabledir = outdir / "tables"
    for path in (figdir, pdfdir, tabledir):
        path.mkdir(parents=True, exist_ok=True)

    lo, hi = (float(x.strip()) for x in args.percentiles.split(",", 1))
    only = parse_names(args.only)
    skip = parse_names(args.skip)

    rows = []
    with Dataset(param_file) as ds:
        lat = np.asarray(ds.variables["lat"][:: args.stride], dtype=np.float64)
        lon = np.asarray(ds.variables["lon"][:: args.stride], dtype=np.float64)
        lat_ascending = bool(lat[0] < lat[-1])
        if not lat_ascending:
            lat = lat[::-1]
        extent = (float(lon.min()), float(lon.max()), float(lat.min()), float(lat.max()))
        land_mask = load_mask(ds, len(lat), len(lon), args.stride)
        if land_mask is not None and not lat_ascending:
            land_mask = land_mask[::-1, :]

        names = variable_names(ds, only, skip)
        print(f"Will plot {len(names)} parameter variable(s)")
        for idx, varname in enumerate(names, start=1):
            var = ds.variables[varname]
            units = getattr(var, "units", "")
            long_name = getattr(var, "long_name", "")
            combos = slice_combinations(ds, var)
            print(f"[{idx}/{len(names)}] {varname}: {len(combos)} panel(s)")

            sample_arrays = []
            sample_labels = []
            for combo in combos:
                arr = read_2d(ds, varname, combo, args.stride)
                if not lat_ascending:
                    arr = arr[::-1, :]
                arr = apply_land_mask(varname, arr, land_mask)
                sample_arrays.append(arr)
                sample_labels.append(slice_label(ds, combo))
            vmin, vmax = color_limits(sample_arrays, args.robust, (lo, hi))

            pdf_path = pdfdir / f"{safe_name(varname)}.pdf"
            use_pdf = len(sample_arrays) > 1
            pdf = PdfPages(pdf_path) if use_pdf else None
            output_files = []
            try:
                for page_start in range(0, len(sample_arrays), args.max_subplots):
                    page_num = page_start // args.max_subplots + 1
                    arrays = sample_arrays[page_start : page_start + args.max_subplots]
                    labels = sample_labels[page_start : page_start + args.max_subplots]
                    suffix = "" if len(sample_arrays) == 1 else f"_page{page_num:02d}"
                    png_path = figdir / f"{safe_name(varname)}{suffix}.png"
                    plot_page(
                        arrays,
                        labels,
                        varname,
                        units,
                        long_name,
                        extent,
                        png_path,
                        pdf,
                        vmin,
                        vmax,
                        args.dpi,
                        args.coastline_resolution,
                    )
                    output_files.append(str(png_path))
            finally:
                if pdf is not None:
                    pdf.close()
                    output_files.append(str(pdf_path))

            rows.append(
                {
                    "variable": varname,
                    "dimensions": ",".join(var.dimensions),
                    "shape": ",".join(str(v) for v in var.shape),
                    "units": units,
                    "long_name": long_name,
                    "n_panels": len(combos),
                    "vmin": vmin,
                    "vmax": vmax,
                    "outputs": ";".join(output_files),
                }
            )

    index_path = tabledir / "global_parameter_plot_index.csv"
    with index_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "variable",
                "dimensions",
                "shape",
                "units",
                "long_name",
                "n_panels",
                "vmin",
                "vmax",
                "outputs",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {index_path}")


if __name__ == "__main__":
    # Matplotlib and Cartopy caches must not land in $HOME on a compute node;
    # the launcher sets MPLCONFIGDIR / XDG_CACHE_HOME, this is the fallback.
    os.environ.setdefault("MPLCONFIGDIR", os.path.join(os.environ.get("TMPDIR", "/tmp"), "mpl_vic_parameter_maps"))
    os.environ.setdefault("XDG_CACHE_HOME", os.path.join(os.environ.get("TMPDIR", "/tmp"), "xdg_vic_parameter_maps"))
    main()
