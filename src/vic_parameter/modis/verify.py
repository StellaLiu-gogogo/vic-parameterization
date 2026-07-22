"""Verify downloaded MODIS files against a frozen CMR inventory."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from .download import _size_matches, load_inventory


def verify_year(
    inventory_path: str | Path,
    year: int,
    output_root: str | Path,
) -> dict[str, Any]:
    """Return a deterministic completeness report for one product-year."""
    document = load_inventory(inventory_path)
    expected = [item for item in document["granules"] if item["year"] == year]
    if not expected:
        raise ValueError(f"Inventory contains no granules for {year}")

    output_root = Path(output_root).resolve()
    missing: list[str] = []
    wrong_size: list[dict[str, int | str]] = []
    expected_paths: set[Path] = set()
    actual_bytes = 0
    for item in expected:
        name = Path(urlparse(item["url"]).path).name
        path = output_root / item["product"] / str(year) / item["tile"] / name
        expected_paths.add(path)
        if not path.is_file():
            missing.append(str(path))
            continue
        size = path.stat().st_size
        actual_bytes += size
        expected_size = item.get("size_bytes")
        if expected_size and not _size_matches(size, expected_size):
            wrong_size.append(
                {"path": str(path), "actual": size, "expected": expected_size}
            )

    products = sorted({item["product"] for item in expected})
    # Only canonical MODIS tile directories are part of the acquisition tree;
    # diagnostic samples may intentionally live in a sibling such as ``qa``.
    actual_files: set[Path] = set()
    partial_files: set[Path] = set()
    product_tiles = {
        product: sorted({item["tile"] for item in expected if item["product"] == product})
        for product in products
    }
    for product, tiles in product_tiles.items():
        year_root = output_root / product / str(year)
        for tile in tiles:
            tile_root = year_root / tile
            if tile_root.exists():
                actual_files.update(tile_root.glob("*"))
                partial_files.update(tile_root.glob("*.partial"))
    unexpected = sorted(
        str(path)
        for path in actual_files
        if path.is_file() and not path.name.endswith(".partial") and path not in expected_paths
    )
    partial = sorted(str(path) for path in partial_files)
    report = {
        "schema_version": 1,
        "verified_utc": datetime.now(timezone.utc).isoformat(),
        "inventory": str(Path(inventory_path).resolve()),
        "products": products,
        "year": year,
        "expected_count": len(expected),
        "present_count": len(expected) - len(missing),
        "actual_bytes": actual_bytes,
        "missing": missing,
        "wrong_size": wrong_size,
        "unexpected": unexpected,
        "partial": partial,
    }
    report["complete"] = not any(
        report[key] for key in ("missing", "wrong_size", "unexpected", "partial")
    )
    return report


def write_report(report: dict[str, Any], destination: str | Path) -> Path:
    """Atomically create a verification report, refusing to overwrite."""
    destination = Path(destination).resolve()
    if destination.exists():
        raise FileExistsError(f"Refusing to overwrite report: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".partial")
    temporary.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    temporary.replace(destination)
    return destination
