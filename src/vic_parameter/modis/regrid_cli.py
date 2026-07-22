"""CLI for the single-tile MCD12Q1 aggregation prototype."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from vic_parameter.netcdf import write_netcdf_atomic

from .plot import plot_land_cover_diagnostics
from .regrid import aggregate_land_cover, convergence_statistics


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="vic-modis-regrid")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--map", type=Path, required=True)
    parser.add_argument("--layer", default="LC_Type2")
    parser.add_argument("--oversample", type=int, default=20)
    parser.add_argument("--compare-oversample", type=int)
    args = parser.parse_args(argv)

    dataset = aggregate_land_cover(
        args.input, layer=args.layer, oversample=args.oversample
    )
    statistics = {
        "minimum_valid_fraction": float(dataset.valid_fraction.min()),
        "maximum_valid_fraction": float(dataset.valid_fraction.max()),
        "maximum_tile_fraction": float(dataset.tile_fraction.max()),
        "active_target_cells": int((dataset.valid_fraction > 0).sum()),
        "maximum_fraction_closure_error": float(
            abs(dataset.class_fraction.sum("land_cover_class") - dataset.valid_fraction).max()
        ),
    }
    if args.compare_oversample:
        comparison = aggregate_land_cover(
            args.input, layer=args.layer, oversample=args.compare_oversample
        )
        statistics["convergence"] = convergence_statistics(dataset, comparison)
    write_netcdf_atomic(dataset, args.output)
    plot_land_cover_diagnostics(dataset, args.map)
    print(json.dumps(statistics, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
