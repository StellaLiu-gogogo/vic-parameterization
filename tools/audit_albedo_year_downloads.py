#!/usr/bin/env python3
"""Re-verify every tile before allowing annual Albedo aggregation."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from vic_parameter.modis.verify import verify_year


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--year", type=int, required=True)
    parser.add_argument("--tiles-file", type=Path, required=True)
    parser.add_argument("--inventory-root", type=Path, required=True)
    parser.add_argument("--raw-root", type=Path, required=True)
    parser.add_argument("--report-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    tiles = [line.strip() for line in args.tiles_file.read_text().splitlines() if line.strip()]
    if len(tiles) != 288 or len(set(tiles)) != 288:
        raise ValueError(f"Expected 288 unique tiles, found {len(tiles)}")
    if args.output.exists():
        raise FileExistsError(f"Refusing to overwrite audit: {args.output}")

    failures: list[dict[str, object]] = []
    total_expected = 0
    total_present = 0
    total_bytes = 0
    for tile in tiles:
        inventory = args.inventory_root / f"MCD43A3_{args.year}_{tile}_inventory.json"
        saved_report = args.report_root / f"MCD43A3_{args.year}_{tile}.json"
        if not inventory.is_file() or not saved_report.is_file():
            failures.append(
                {
                    "tile": tile,
                    "reason": "missing_inventory_or_saved_report",
                    "inventory_exists": inventory.is_file(),
                    "saved_report_exists": saved_report.is_file(),
                }
            )
            continue
        saved = json.loads(saved_report.read_text())
        fresh = verify_year(inventory, args.year, args.raw_root)
        total_expected += int(fresh["expected_count"])
        total_present += int(fresh["present_count"])
        total_bytes += int(fresh["actual_bytes"])
        if not saved.get("complete") or not fresh["complete"]:
            failures.append(
                {
                    "tile": tile,
                    "reason": "verification_incomplete",
                    "saved_complete": bool(saved.get("complete")),
                    "fresh": fresh,
                }
            )

    result = {
        "schema_version": 1,
        "product": "MCD43A3",
        "year": args.year,
        "tile_count": len(tiles),
        "complete_tile_count": len(tiles) - len(failures),
        "expected_granule_count": total_expected,
        "present_granule_count": total_present,
        "actual_bytes": total_bytes,
        "failures": failures,
        "complete": not failures and total_expected == total_present,
        "verified_utc": datetime.now(timezone.utc).isoformat(),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps(result, sort_keys=True))
    return 0 if result["complete"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
