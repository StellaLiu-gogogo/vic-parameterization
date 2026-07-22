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
    granules = sorted(unique.values(), key=lambda item: item.doy)
    expected = EXPECTED[args.product] + (
        1 if args.product == "MCD43A3" and calendar.isleap(args.year) else 0
    )
    if len(granules) != expected:
        raise ValueError(f"Found {len(granules)} unique granules; expected {expected}")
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
