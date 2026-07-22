#!/usr/bin/env python3
"""Plot a latitude-stretched diagnostic for a very high-latitude MODIS tile."""

from __future__ import annotations

import argparse
from pathlib import Path

import cartopy.crs as ccrs
import matplotlib.pyplot as plt
import numpy as np
import xarray as xr


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"Refusing to overwrite: {args.output}")
    with xr.open_dataset(args.input) as source:
        dataset = source.load()
    finite = np.abs(dataset.difference.values[np.isfinite(dataset.difference.values)])
    limit = max(float(np.quantile(finite, 0.98)), 0.005) if finite.size else 0.1
    projection = ccrs.PlateCarree()
    fig, axes = plt.subplots(
        4, 4, figsize=(16, 12), subplot_kw={"projection": projection},
        constrained_layout=True,
    )
    extent = [float(dataset.lon.min()), float(dataset.lon.max()),
              float(dataset.lat.min()), float(dataset.lat.max())]
    mesh = None
    for veg_class, axis in enumerate(axes.flat, start=1):
        mesh = axis.pcolormesh(
            dataset.lon, dataset.lat, dataset.difference.sel(veg_class=veg_class),
            shading="nearest", cmap="coolwarm", vmin=-limit, vmax=limit,
            transform=projection,
        )
        axis.coastlines(resolution="110m", linewidth=0.4)
        axis.set_extent(extent, crs=projection)
        axis.set_aspect("auto")
        axis.set_title(f"VIC class {veg_class}")
    fig.colorbar(mesh, ax=axes, shrink=0.65, label="albedo difference")
    fig.suptitle(
        "July 2003 Dropper-compatible minus MCD43-own-QA WSA\n"
        "Latitude visually stretched for high-latitude QA; not map-true aspect"
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_suffix(args.output.suffix + ".partial")
    fig.savefig(temporary, dpi=170, format="png")
    plt.close(fig)
    temporary.replace(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
