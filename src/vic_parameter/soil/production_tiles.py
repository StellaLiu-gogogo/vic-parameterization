"""Dry-run production tiling derived from the authoritative VIC domain."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import xarray as xr


def active_tile_manifest(
    domain: xr.Dataset,
    *,
    tile_degrees: float = 10.0,
) -> dict[str, object]:
    """Return active regular tiles without scheduling or writing products."""
    if not np.isclose(tile_degrees / (1.0 / 12.0), round(tile_degrees * 12)):
        raise ValueError("Tile size must contain an integer number of 5-minute cells")
    if "mask" not in domain or domain.mask.dims != ("lat", "lon"):
        raise ValueError("Domain must contain a lat/lon mask")
    lat = np.asarray(domain.lat, dtype=np.float64)
    lon = np.asarray(domain.lon, dtype=np.float64)
    if np.any(np.diff(lat) <= 0) or np.any(np.diff(lon) <= 0):
        raise ValueError("Domain coordinates must be strictly ascending")
    cells = int(round(tile_degrees * 12))
    if lat.size % cells or lon.size % cells:
        raise ValueError("Domain dimensions do not close onto requested tiles")
    nlat = lat.size // cells
    nlon = lon.size // cells
    active = np.asarray(domain.mask) > 0
    counts = active.reshape(nlat, cells, nlon, cells).sum(axis=(1, 3))
    tiles = []
    for lat_index in range(nlat):
        for lon_index in range(nlon):
            count = int(counts[lat_index, lon_index])
            if not count:
                continue
            row_start = lat_index * cells
            column_start = lon_index * cells
            south = round(float(lat[row_start] - 1.0 / 24.0), 10)
            west = round(float(lon[column_start] - 1.0 / 24.0), 10)
            tiles.append(
                {
                    "tile_id": f"lat{south:+06.1f}_lon{west:+07.1f}",
                    "south": south,
                    "north": round(south + tile_degrees, 10),
                    "west": west,
                    "east": round(west + tile_degrees, 10),
                    "row_start": row_start,
                    "row_stop": row_start + cells,
                    "column_start": column_start,
                    "column_stop": column_start + cells,
                    "active_cell_count": count,
                }
            )
    return {
        "schema_version": 1,
        "status": "dry_run_only_not_authorized_for_global_production",
        "tile_degrees": tile_degrees,
        "cells_per_tile_dimension": cells,
        "domain_shape": {"lat": int(lat.size), "lon": int(lon.size)},
        "active_tile_count": len(tiles),
        "active_cell_count": int(active.sum()),
        "tiles": tiles,
    }


def authorize_candidate_manifest(path: str | Path) -> dict[str, object]:
    """Promote a validated dry run to candidate production without changing tiles."""
    source = Path(path).resolve()
    raw = source.read_bytes()
    payload = json.loads(raw)
    if payload.get("status") != "dry_run_only_not_authorized_for_global_production":
        raise ValueError("Source is not an unauthorized dry-run manifest")
    if payload.get("active_tile_count") != len(payload.get("tiles", [])):
        raise ValueError("Tile count does not match manifest contents")
    if payload.get("active_tile_count") != 303:
        raise ValueError("Expected 303 active global 10-degree tiles")
    promoted = dict(payload)
    promoted.update(
        {
            "status": "authorized_candidate_intermediate_production",
            "authorization_scope": (
                "SoilGrids2 continuous-Cosby candidate intermediate tiles only; "
                "not a complete or publishable VIC soil parameter file"
            ),
            "source_dry_run_manifest": str(source),
            "source_dry_run_sha256": hashlib.sha256(raw).hexdigest(),
        }
    )
    return promoted
