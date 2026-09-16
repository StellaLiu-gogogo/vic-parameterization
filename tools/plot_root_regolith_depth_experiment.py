#!/usr/bin/env python3
"""Plot the global Nauta versus root--regolith depth sensitivity."""

from __future__ import annotations

from argparse import ArgumentParser
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.colors import BoundaryNorm, ListedColormap
from netCDF4 import Dataset
import numpy as np


def main() -> None:
    parser = ArgumentParser()
    parser.add_argument("diagnostic", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--stride", type=int, default=2)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"Refusing to overwrite {args.output}")
    with Dataset(args.diagnostic) as source:
        source.set_auto_mask(False)
        step = args.stride
        lat = np.asarray(source["lat"][::step])
        lon = np.asarray(source["lon"][::step])
        mask = np.asarray(source["run_cell"][::step, ::step] > 0)
        def read(name):
            values = np.asarray(source[name][::step, ::step], dtype=np.float64)
            values[~mask | (values <= -9990)] = np.nan
            return values
        nauta = read("layer2_depth_nauta_m")
        experiment = read("layer2_depth_experiment_m")
        delta = read("layer2_depth_delta_m")
        limiter = read("limiting_source")

    extent = [lon[0], lon[-1], lat[0], lat[-1]]
    fig, axes = plt.subplots(2, 2, figsize=(15, 7.8), constrained_layout=True)
    common = dict(origin="lower", extent=extent, aspect="auto", interpolation="nearest")
    first = axes[0, 0].imshow(nauta, vmin=0.3, vmax=5, cmap="viridis", **common)
    axes[0, 0].set_title("Nauta MPR layer 2 depth")
    fig.colorbar(first, ax=axes[0, 0], label="m", shrink=0.82)
    second = axes[0, 1].imshow(experiment, vmin=0.3, vmax=3, cmap="viridis", **common)
    axes[0, 1].set_title("Root–regolith sensitivity layer 2 depth")
    fig.colorbar(second, ax=axes[0, 1], label="m", shrink=0.82)
    third = axes[1, 0].imshow(delta, vmin=-4.7, vmax=2.4, cmap="RdBu_r", **common)
    axes[1, 0].set_title("Sensitivity minus Nauta")
    fig.colorbar(third, ax=axes[1, 0], label="m", shrink=0.82)
    colors = ["#4c78a8", "#59a14f", "#f28e2b", "#e15759"]
    fourth = axes[1, 1].imshow(
        limiter, cmap=ListedColormap(colors), norm=BoundaryNorm([0.5, 1.5, 2.5, 3.5, 4.5], 4), **common
    )
    axes[1, 1].set_title("Controlling constraint")
    bar = fig.colorbar(fourth, ax=axes[1, 1], ticks=[1, 2, 3, 4], shrink=0.82)
    bar.ax.set_yticklabels(["Stocker root", "Pelletier", "3 m cap", "0.6 m minimum"])
    for axis in axes.flat:
        axis.set_xlabel("Longitude"); axis.set_ylabel("Latitude")
        axis.set_xlim(-180, 180); axis.set_ylim(-56, 84)
    fig.suptitle("Global 5′ effective-depth sensitivity", fontsize=15)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.output, dpi=180)
    plt.close(fig)


if __name__ == "__main__":
    main()
