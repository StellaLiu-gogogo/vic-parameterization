"""CLI and Cartopy diagnostics for continuous MODIS QA prototypes."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cartopy.crs as ccrs
import matplotlib.pyplot as plt

from vic_parameter.netcdf import write_netcdf_atomic

from .continuous import CONTINUOUS_PRODUCTS, aggregate_continuous


def plot(dataset, product: str, destination: Path) -> None:
    if destination.exists():
        raise FileExistsError(f"Refusing to overwrite map: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    science = CONTINUOUS_PRODUCTS[product].output_name
    strict = dataset[f"{science}_strict"]
    usable = dataset[f"{science}_usable"]
    projection = ccrs.PlateCarree()
    figure, axes = plt.subplots(1, 3, figsize=(17, 5), subplot_kw={"projection": projection}, constrained_layout=True)
    panels = [
        (strict, "Strict-QA mean", "viridis"),
        (usable, "Usable-QA mean", "viridis"),
        (dataset.valid_fraction_usable - dataset.valid_fraction_strict,
         "Usable minus strict coverage", "magma"),
    ]
    extent = [float(dataset.lon.min()), float(dataset.lon.max()), float(dataset.lat.min()), float(dataset.lat.max())]
    for axis, (data, title, cmap) in zip(axes, panels):
        mesh = axis.pcolormesh(dataset.lon, dataset.lat, data, shading="nearest", cmap=cmap, transform=projection)
        axis.coastlines(resolution="110m", linewidth=0.6)
        axis.set_extent(extent, crs=projection)
        axis.set_title(title)
        figure.colorbar(mesh, ax=axis, shrink=0.75)
    figure.suptitle(f"{product}; aligned subcell aggregation; oversample={dataset.attrs['oversample']}")
    figure.savefig(destination, dpi=180)
    plt.close(figure)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="vic-modis-continuous")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--product", choices=sorted(CONTINUOUS_PRODUCTS), required=True)
    parser.add_argument("--oversample", type=int, default=20)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--map", type=Path, required=True)
    args = parser.parse_args(argv)
    dataset = aggregate_continuous(args.input, product=args.product, oversample=args.oversample)
    science = CONTINUOUS_PRODUCTS[args.product].output_name
    statistics = {
        "strict_active_cells": int(dataset[f"{science}_strict"].count()),
        "usable_active_cells": int(dataset[f"{science}_usable"].count()),
        "mean_strict_valid_fraction": float(dataset.valid_fraction_strict.mean()),
        "mean_usable_valid_fraction": float(dataset.valid_fraction_usable.mean()),
    }
    write_netcdf_atomic(dataset, args.output)
    plot(dataset, args.product, args.map)
    dataset.close()
    print(json.dumps(statistics, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
