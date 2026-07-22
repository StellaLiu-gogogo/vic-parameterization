#!/usr/bin/env python3
"""Freeze independent full-year inventories for one continuous-MODIS pilot tile."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from vic_parameter.modis.inventory import query_inventory


EXPECTED = {"MCD15A2H": 46, "MCD43A3": 365, "MOD13A1": 23}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tile", required=True)
    parser.add_argument("--year", type=int, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    results = {}
    start = f"{args.year}-01-01T00:00:00Z"
    end = f"{args.year}-12-31T23:59:59Z"
    for product, expected_count in EXPECTED.items():
        destination = args.output_dir / f"{product}_{args.year}_{args.tile}_inventory.json"
        if destination.exists():
            raise FileExistsError(f"Refusing to overwrite: {destination}")
        granules = query_inventory(product, start, end, tiles={args.tile})
        if len(granules) != expected_count:
            raise ValueError(
                f"{product} returned {len(granules)} granules; expected {expected_count}"
            )
        document = {
            "schema_version": 1,
            "created_utc": datetime.now(timezone.utc).isoformat(),
            "purpose": "full-year continuous vegetation production pilot",
            "product": product,
            "year": args.year,
            "tile": args.tile,
            "count": len(granules),
            "expected_bytes": sum(item.size_bytes or 0 for item in granules),
            "granules": [asdict(item) for item in granules],
        }
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_suffix(destination.suffix + ".partial")
        temporary.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n")
        temporary.replace(destination)
        results[product] = {
            "inventory": str(destination.resolve()),
            "count": len(granules),
            "expected_bytes": document["expected_bytes"],
        }
    print(json.dumps(results, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
