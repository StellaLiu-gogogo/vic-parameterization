#!/usr/bin/env python3
"""Build compact 2003-2022 tile-month plans from the frozen MCD12 tile set."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from vic_parameter.modis.download import load_inventory
from vic_parameter.modis.production_plan import build_tile_month_plan, write_plan


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mcd12-inventory", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--start-year", type=int, default=2003)
    parser.add_argument("--end-year", type=int, default=2022)
    args = parser.parse_args()
    inventory = load_inventory(args.mcd12_inventory)
    reference = [g for g in inventory["granules"] if g["year"] == args.start_year]
    tiles = sorted({g["tile"] for g in reference})
    if len(tiles) != len(reference):
        raise ValueError("Reference MCD12 year has duplicate tiles")
    results = {}
    for product in ("MCD15A2H", "MCD43A3", "MOD13A1"):
        plan = build_tile_month_plan(
            product=product,
            years=range(args.start_year, args.end_year + 1),
            tiles=tiles,
        )
        destination = args.output_dir / f"{product}_{args.start_year}_{args.end_year}_tile_month_plan.json"
        write_plan(plan, destination)
        results[product] = {
            "path": str(destination.resolve()),
            "batches": plan["batch_count"],
            "months": plan["month_count"],
            "tiles": plan["tile_count"],
            "bytes": destination.stat().st_size,
        }
    print(json.dumps(results, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
