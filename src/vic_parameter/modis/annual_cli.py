"""CLI for annual MCD12Q1 aggregation."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from vic_parameter.netcdf import write_netcdf_atomic

from .annual import aggregate_land_cover_year, inventory_paths
from .download import load_inventory
from .plot import plot_land_cover_diagnostics


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="vic-modis-annual")
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--year", type=int, required=True)
    parser.add_argument("--raw-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--map", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--layer", default="LC_Type2")
    parser.add_argument("--oversample", type=int, default=40)
    args = parser.parse_args(argv)
    if args.report.exists():
        raise FileExistsError(f"Refusing to overwrite report: {args.report}")

    inventory = load_inventory(args.inventory)
    paths = inventory_paths(inventory, args.year, args.raw_root)
    dataset, statistics = aggregate_land_cover_year(
        paths, year=args.year, layer=args.layer, oversample=args.oversample
    )
    dataset.attrs["source_inventory"] = str(args.inventory.resolve())
    write_netcdf_atomic(dataset, args.output)
    plot_land_cover_diagnostics(dataset, args.map)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.report.with_suffix(args.report.suffix + ".partial")
    temporary.write_text(json.dumps(statistics, indent=2, sort_keys=True) + "\n")
    temporary.replace(args.report)
    dataset.close()
    print(json.dumps(statistics, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
