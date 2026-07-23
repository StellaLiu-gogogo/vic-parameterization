#!/usr/bin/env python3
"""Freeze one product-year inventory using bounded monthly CMR queries."""

from __future__ import annotations

import argparse
import calendar
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from vic_parameter.modis.inventory import query_inventory


EXPECTED = {"MCD15A2H": 46, "MCD43A3": 365, "MOD13A1": 23}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--product", choices=sorted(EXPECTED), required=True)
    parser.add_argument("--tile", required=True)
    parser.add_argument("--year", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument(
        "--allow-missing-doy", type=int, action="append", default=[],
        help="Explicitly documented source acquisition DOY that CMR does not provide",
    )
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"Refusing to overwrite: {args.output}")
    queries = []
    for month in range(1, 13):
        last = calendar.monthrange(args.year, month)[1]
        queries.append((
            f"{args.year}-{month:02d}-01T00:00:00Z",
            f"{args.year}-{month:02d}-{last:02d}T23:59:59Z",
        ))

    def query(bounds):
        return query_inventory(args.product, bounds[0], bounds[1], tiles={args.tile})

    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        groups = list(executor.map(query, queries))
    unique = {item.producer_granule_id: item for group in groups for item in group}
    by_doy = {}
    for item in unique.values():
        by_doy.setdefault(item.doy, []).append(item)
    duplicate_candidates = {
        str(doy): sorted(item.producer_granule_id for item in items)
        for doy, items in by_doy.items() if len(items) > 1
    }
    # The final dot-delimited identifier field is the production timestamp.
    # Lexical maximum therefore selects the most recently processed replacement.
    granules = [
        max(items, key=lambda item: item.producer_granule_id)
        for doy, items in sorted(by_doy.items())
    ]
    cadence = {"MCD15A2H": 8, "MCD43A3": 1, "MOD13A1": 16}[args.product]
    expected_doys = list(range(1, 366 + int(calendar.isleap(args.year)), cadence))
    actual_doys = {item.doy for item in granules}
    missing_doys = sorted(set(expected_doys) - actual_doys)
    unexpected_doys = sorted(actual_doys - set(expected_doys))
    allowed_missing = sorted(set(args.allow_missing_doy))
    if missing_doys != allowed_missing or unexpected_doys:
        raise ValueError(
            f"Acquisition calendar mismatch: missing={missing_doys}, "
            f"allowed_missing={allowed_missing}, unexpected={unexpected_doys}, "
            f"duplicates={duplicate_candidates}"
        )
    document = {
        "schema_version": 1,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "purpose": "full-year continuous vegetation production pilot",
        "query_strategy": "12 bounded calendar-month CMR queries",
        "product": args.product,
        "year": args.year,
        "tile": args.tile,
        "count": len(granules),
        "expected_bytes": sum(item.size_bytes or 0 for item in granules),
        "expected_doys": expected_doys,
        "missing_doys": missing_doys,
        "allowed_missing_doys": allowed_missing,
        "duplicate_candidates": duplicate_candidates,
        "duplicate_resolution": (
            "latest production timestamp selected per product/tile/acquisition DOY"
        ),
        "granules": [asdict(item) for item in granules],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_suffix(args.output.suffix + ".partial")
    temporary.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n")
    temporary.replace(args.output)
    print(json.dumps({"output": str(args.output.resolve()), "count": len(granules), "expected_bytes": document["expected_bytes"]}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
