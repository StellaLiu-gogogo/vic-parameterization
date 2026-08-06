"""CLI and maps for vegetation-class-conditioned MODIS observations."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cartopy.crs as ccrs
import matplotlib.pyplot as plt
import numpy as np

from vic_parameter.netcdf import write_netcdf_atomic

from .class_conditioned import aggregate_by_vegetation_class
from .continuous import CONTINUOUS_PRODUCTS


def plot_classes(dataset, product: str, destination: Path) -> None:
    if destination.exists():
        raise FileExistsError(f"Refusing to overwrite map: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    name = CONTINUOUS_PRODUCTS[product].output_name
    values = dataset[f"{name}_usable"]
    finite = values.values[np.isfinite(values.values)]
    if finite.size:
        vmin, vmax = (float(np.quantile(finite, 0.02)), float(np.quantile(finite, 0.98)))
    else:
        vmin, vmax = (0.0, 1.0)
    projection = ccrs.PlateCarree()
    figure, axes = plt.subplots(4, 4, figsize=(16, 15), subplot_kw={"projection": projection}, constrained_layout=True)
    extent = [float(dataset.lon.min()), float(dataset.lon.max()), float(dataset.lat.min()), float(dataset.lat.max())]
    mesh = None
    for veg_class, axis in enumerate(axes.flat, start=1):
        data = values.sel(veg_class=veg_class)
        mesh = axis.pcolormesh(dataset.lon, dataset.lat, data, shading="nearest", cmap="viridis", vmin=vmin, vmax=vmax, transform=projection)
        axis.coastlines(resolution="110m", linewidth=0.4)
        axis.set_extent(extent, crs=projection)
        axis.set_title(f"Intermediate slot {veg_class} (LC_Type2 raw {veg_class - 1})")
    figure.colorbar(mesh, ax=axes, shrink=0.55, label=CONTINUOUS_PRODUCTS[product].units)
    figure.suptitle(f"{product}: usable-QA class-conditioned means")
    figure.savefig(destination, dpi=170)
    plt.close(figure)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="vic-modis-by-class")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--land-cover", type=Path, required=True)
    parser.add_argument("--product", choices=sorted(CONTINUOUS_PRODUCTS), required=True)
    parser.add_argument("--oversample", type=int, default=20)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--map", type=Path, required=True)
    args = parser.parse_args(argv)
    dataset = aggregate_by_vegetation_class(
        args.input, args.land_cover, product=args.product, oversample=args.oversample
    )
    name = CONTINUOUS_PRODUCTS[args.product].output_name
    strict = dataset[f"{name}_strict"]
    usable = dataset[f"{name}_usable"]
    def value_range(values):
        finite = values.values[np.isfinite(values.values)]
        return [float(finite.min()), float(finite.max())] if finite.size else None
    statistics = {
        "strict_class_cells": int(strict.count()),
        "usable_class_cells": int(usable.count()),
        "strict_range": value_range(strict),
        "usable_range": value_range(usable),
    }
    write_netcdf_atomic(dataset, args.output)
    plot_classes(dataset, args.product, args.map)
    dataset.close()
    print(json.dumps(statistics, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
