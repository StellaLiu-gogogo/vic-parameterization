#!/usr/bin/env python3
"""Split audited global inventories into independently verifiable tile files."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--inventory", type=Path, action="append", required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--tile-list", type=Path, required=True)
    args = parser.parse_args()
    documents = [json.loads(path.read_text()) for path in args.inventory]
    tiles = sorted(set(documents[0]["tiles"]))
    if len(tiles) != 288:
        raise ValueError(f"Expected 288 tiles, found {len(tiles)}")
    if any(sorted(document["tiles"]) != tiles for document in documents):
        raise ValueError("Global inventories do not contain identical tile sets")

    created = 0
    for document in documents:
        product = document["product"]
        year = int(document["year"])
        missing = document.get("missing_doys_by_tile", {})
        for tile in tiles:
            granules = [
                item for item in document["granules"] if item["tile"] == tile
            ]
            destination = (
                args.output_dir / product /
                f"{product}_{year}_{tile}_inventory.json"
            )
            if destination.exists():
                raise FileExistsError(f"Refusing to overwrite: {destination}")
            payload = {
                "schema_version": 1,
                "created_utc": document["created_utc"],
                "source": document["source"],
                "purpose": "global tile-year download and verification",
                "parent_inventory": str(
                    args.inventory[[d["product"] for d in documents].index(product)].resolve()
                ),
                "product": product,
                "year": year,
                "tile": tile,
                "count": len(granules),
                "expected_bytes": sum(item.get("size_bytes") or 0 for item in granules),
                "expected_doys": document["expected_doys"],
                "missing_doys": missing.get(tile, []),
                "granules": granules,
            }
            destination.parent.mkdir(parents=True, exist_ok=True)
            temporary = destination.with_suffix(destination.suffix + ".partial")
            temporary.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
            temporary.replace(destination)
            created += 1
    expected_tile_text = "\n".join(tiles) + "\n"
    if args.tile_list.exists():
        if args.tile_list.read_text() != expected_tile_text:
            raise ValueError("Existing tile list differs from inventory tile set")
    else:
        args.tile_list.parent.mkdir(parents=True, exist_ok=True)
        temporary = args.tile_list.with_suffix(args.tile_list.suffix + ".partial")
        temporary.write_text(expected_tile_text)
        temporary.replace(args.tile_list)
    print(json.dumps({"tiles": len(tiles), "inventories": created}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
