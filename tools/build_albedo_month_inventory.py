#!/usr/bin/env python3
"""Freeze MCD43 daily and matching MCD15 8-day inputs for a monthly QA gate."""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from vic_parameter.modis.inventory import query_inventory


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tile", action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"Refusing to overwrite: {args.output}")
    tiles = sorted(set(args.tile))
    jobs = []
    for tile in tiles:
        jobs.extend([
            # Include A177 (June 26): Dropper's 8-day interval contributes
            # three days to July, while the own-QA route still uses only
            # daily A182..A212.
            ("MCD43A3", tile, "2003-06-26T00:00:00Z", "2003-06-26T23:59:59Z"),
            ("MCD43A3", tile, "2003-07-01T00:00:00Z", "2003-07-31T23:59:59Z"),
            # A2003177 begins June 26 and contributes July 1-3 in Dropper's
            # eight-day interval splitting; A2003209 begins July 28.
            ("MCD15A2H", tile, "2003-06-26T00:00:00Z", "2003-07-31T23:59:59Z"),
        ])

    def query(job):
        product, tile, start, end = job
        return query_inventory(product, start, end, tiles={tile})

    with ThreadPoolExecutor(max_workers=4) as executor:
        groups = list(executor.map(query, jobs))
    granules = {g.producer_granule_id: g for group in groups for g in group}
    items = sorted(granules.values(), key=lambda g: (g.product, g.tile, g.year, g.doy))
    expected = {"MCD43A3": 32 * len(tiles), "MCD15A2H": 5 * len(tiles)}
    counts = {product: sum(g.product == product for g in items) for product in expected}
    if counts != expected:
        raise ValueError(f"Unexpected monthly inventory counts: {counts}; expected {expected}")
    document = {
        "schema_version": 1,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "purpose": "July 2003 albedo temporal-method gate",
        "tiles": tiles,
        "count": len(items),
        "counts_by_product": counts,
        "expected_bytes": sum(g.size_bytes or 0 for g in items),
        "granules": [asdict(g) for g in items],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_suffix(args.output.suffix + ".partial")
    temporary.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n")
    temporary.replace(args.output)
    print(json.dumps({"output": str(args.output.resolve()), "count": len(items), "counts": counts}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
