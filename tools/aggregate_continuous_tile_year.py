#!/usr/bin/env python3
"""Aggregate one MODIS continuous product tile-year without tile-level maps."""

from __future__ import annotations

import argparse
import calendar
import json
from pathlib import Path

from vic_parameter.modis.continuous import CONTINUOUS_PRODUCTS
from vic_parameter.modis.tile_year import PRODUCT_KEYS, aggregate_tile_year_monthly
from vic_parameter.netcdf import write_netcdf_atomic
from vic_parameter.vegetation_qa import vegetation_field_report


def _write_json_atomic(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".partial")
    temporary.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    temporary.replace(path)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--raw-root", type=Path, required=True)
    parser.add_argument("--mcd12-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--oversample", type=int, default=20)
    args = parser.parse_args()

    if args.output.exists() or args.report.exists():
        raise FileExistsError("Refusing to overwrite aggregation output/report")

    inventory = json.loads(args.inventory.read_text())
    product = inventory["product"]
    year = int(inventory["year"])
    tile = inventory["tile"]
    if product not in PRODUCT_KEYS:
        raise ValueError(f"Unsupported product: {product}")

    files = sorted((args.raw_root / product / str(year) / tile).glob("*.hdf"))
    land_cover = sorted((args.mcd12_root / "MCD12Q1" / str(year) / tile).glob("*.hdf"))
    if len(land_cover) != 1:
        raise ValueError(f"Expected one MCD12 file for {year} {tile}, found {land_cover}")

    dataset = aggregate_tile_year_monthly(
        files,
        land_cover[0],
        product=product,
        year=year,
        oversample=args.oversample,
        allowed_missing_doys=set(inventory.get("missing_doys", [])),
    )

    variable = CONTINUOUS_PRODUCTS[PRODUCT_KEYS[product]].output_name
    physics_variable = {
        "lai": "lai",
        "albedo_wsa": "albedo_wsa",
        "ndvi": "ndvi",
    }[variable]

    months = []
    for month in range(1, 13):
        month_report = {"month": month, "calendar_days": calendar.monthrange(year, month)[1]}
        for tier in ("strict", "usable"):
            field = dataset[f"{variable}_{tier}"].sel(month=month)
            support_days = dataset[f"valid_temporal_days_{tier}"].sel(month=month)
            month_report[tier] = vegetation_field_report(
                field,
                variable=physics_variable,
                expected_temporal_days=month_report["calendar_days"],
                valid_temporal_days=support_days,
            )
        months.append(month_report)

    write_netcdf_atomic(dataset, args.output)
    report = {
        "product": product,
        "year": year,
        "tile": tile,
        "inventory": str(args.inventory.resolve()),
        "source_files": len(files),
        "inventory_count": int(inventory["count"]),
        "expected_bytes": int(inventory.get("expected_bytes") or 0),
        "allowed_missing_doys": sorted(inventory.get("missing_doys", [])),
        "oversample": args.oversample,
        "output": str(args.output.resolve()),
        "months": months,
    }
    _write_json_atomic(args.report, report)
    dataset.close()
    print(json.dumps({"product": product, "year": year, "tile": tile, "source_files": len(files)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
