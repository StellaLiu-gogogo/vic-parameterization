#!/usr/bin/env python3
"""Freeze and audit one global product-year inventory for the 288-tile domain."""

from __future__ import annotations

import argparse
import calendar
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from vic_parameter.modis.inventory import CMR_GRANULES, query_inventory


CADENCE = {"MCD15A2H": 8, "MCD43A3": 1, "MOD13A1": 16}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--product", choices=sorted(CADENCE), required=True)
    parser.add_argument("--year", type=int, required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args()
    for path in (args.output, args.report):
        if path.exists():
            raise FileExistsError(f"Refusing to overwrite: {path}")

    plan = json.loads(args.plan.read_text())
    if plan["product"] != args.product:
        raise ValueError("Plan product does not match requested product")
    tiles = sorted({batch["tile"] for batch in plan["batches"]})
    if len(tiles) != 288:
        raise ValueError(f"Expected 288 production tiles, found {len(tiles)}")

    queries = []
    for month in range(1, 13):
        last = calendar.monthrange(args.year, month)[1]
        queries.append((
            f"{args.year}-{month:02d}-01T00:00:00Z",
            f"{args.year}-{month:02d}-{last:02d}T23:59:59Z",
        ))

    def query(bounds):
        return query_inventory(
            args.product, bounds[0], bounds[1], tiles=set(tiles)
        )

    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        groups = list(executor.map(query, queries))
    unique_ids = {
        item.producer_granule_id: item for group in groups for item in group
    }
    by_acquisition = {}
    for item in unique_ids.values():
        by_acquisition.setdefault((item.tile, item.doy), []).append(item)
    selected = [
        max(items, key=lambda item: item.producer_granule_id)
        for key, items in sorted(by_acquisition.items())
    ]

    expected_doys = list(
        range(
            1, 366 + int(calendar.isleap(args.year)), CADENCE[args.product]
        )
    )
    expected_set = set(expected_doys)
    tile_doys = {
        tile: {item.doy for item in selected if item.tile == tile}
        for tile in tiles
    }
    missing_by_tile = {
        tile: sorted(expected_set - doys)
        for tile, doys in tile_doys.items() if doys != expected_set
    }
    empty_tiles = [tile for tile, doys in tile_doys.items() if not doys]
    unexpected = {
        tile: sorted(doys - expected_set)
        for tile, doys in tile_doys.items() if doys - expected_set
    }
    if empty_tiles or unexpected:
        raise ValueError(
            f"Inventory audit failed: empty_tiles={empty_tiles}, "
            f"unexpected_doys={unexpected}"
        )
    duplicates = {
        f"{tile}_{doy:03d}": sorted(
            item.producer_granule_id for item in items
        )
        for (tile, doy), items in by_acquisition.items() if len(items) > 1
    }
    document = {
        "schema_version": 1,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "source": CMR_GRANULES,
        "purpose": "global 288-tile continuous vegetation benchmark",
        "product": args.product,
        "year": args.year,
        "tiles": tiles,
        "tile_count": len(tiles),
        "count": len(selected),
        "expected_bytes": sum(item.size_bytes or 0 for item in selected),
        "expected_doys": expected_doys,
        "missing_doys_by_tile": missing_by_tile,
        "duplicate_candidates": duplicates,
        "duplicate_resolution": (
            "latest production timestamp selected per product/tile/acquisition DOY"
        ),
        "granules": [asdict(item) for item in selected],
    }
    report = {
        "product": args.product,
        "year": args.year,
        "tile_count": len(tiles),
        "granule_count": len(selected),
        "expected_bytes": document["expected_bytes"],
        "complete_tiles": sum(not value for value in tile_doys.values()),
        "tiles_with_missing_doys": len(missing_by_tile),
        "total_missing_tile_acquisitions": sum(
            len(doys) for doys in missing_by_tile.values()
        ),
        "missing_doys_by_tile": missing_by_tile,
        "duplicate_acquisition_count": len(duplicates),
        "duplicate_candidates": duplicates,
        "empty_tiles": empty_tiles,
        "unexpected_doys": unexpected,
    }
    # Correct complete-tile count after preserving the explicit audit fields.
    report["complete_tiles"] = len(tiles) - len(missing_by_tile)

    for destination, payload in ((args.output, document), (args.report, report)):
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_suffix(destination.suffix + ".partial")
        temporary.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
        temporary.replace(destination)
    print(json.dumps({
        "product": args.product,
        "tiles": len(tiles),
        "granules": len(selected),
        "gib": document["expected_bytes"] / 1024**3,
        "tiles_with_missing": len(missing_by_tile),
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
