"""Deterministic tile-month work plans for MODIS vegetation production."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from .temporal import monthly_contributions


PRODUCT_OUTPUTS = {
    "MCD15A2H": "lai",
    "MCD43A3": "albedo_wsa",
    "MOD13A1": "ndvi",
}


def build_tile_month_plan(
    *, product: str, years: range, tiles: list[str]
) -> dict:
    """Build a URL-independent plan; remote identities are frozen per batch later."""
    if product not in PRODUCT_OUTPUTS:
        raise ValueError(f"Unsupported product: {product}")
    canonical_tiles = sorted(set(tiles))
    if len(canonical_tiles) != len(tiles):
        raise ValueError("Duplicate tiles in production plan")
    months = []
    batches = []
    for year in years:
        for month in range(1, 13):
            contributions = monthly_contributions(product, year, month)
            month_key = f"{year}{month:02d}"
            acquisitions = [
                {
                    "year": item.year,
                    "doy": item.doy,
                    "overlap_days": item.overlap_days,
                    "composite_days": item.composite_days,
                }
                for item in contributions
            ]
            months.append(
                {
                    "month_key": month_key,
                    "year": year,
                    "month": month,
                    "acquisitions": acquisitions,
                }
            )
            for tile in canonical_tiles:
                batches.append(
                    {
                        "batch_id": f"{product}_{year}{month:02d}_{tile}",
                        "product": product,
                        "year": year,
                        "month": month,
                        "tile": tile,
                        "month_key": month_key,
                    }
                )
    return {
        "schema_version": 1,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "purpose": "bounded tile-month MODIS vegetation production plan",
        "product": product,
        "output_variable": PRODUCT_OUTPUTS[product],
        "years": [years.start, years.stop - 1],
        "tile_count": len(canonical_tiles),
        "month_count": len(months),
        "batch_count": len(batches),
        "months": months,
        "batches": batches,
    }


def write_plan(document: dict, destination: str | Path) -> Path:
    destination = Path(destination).resolve()
    if destination.exists():
        raise FileExistsError(f"Refusing to overwrite: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".partial")
    temporary.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n")
    temporary.replace(destination)
    return destination
