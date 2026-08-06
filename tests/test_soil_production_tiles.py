import json

import numpy as np
import xarray as xr

from vic_parameter.soil.production_tiles import (
    active_tile_manifest,
    authorize_candidate_manifest,
)


def test_active_tile_manifest_excludes_empty_tiles_and_closes_counts():
    mask = np.zeros((12, 24), dtype=np.uint8)
    mask[:, :12] = 1
    domain = xr.Dataset(
        {"mask": (("lat", "lon"), mask)},
        coords={
            "lat": (np.arange(12) + 0.5) / 12,
            "lon": (np.arange(24) + 0.5) / 12,
        },
    )
    report = active_tile_manifest(domain, tile_degrees=1.0)
    assert report["active_tile_count"] == 1
    assert report["active_cell_count"] == 144
    assert report["status"] == "dry_run_only_not_authorized_for_global_production"


def test_authorize_candidate_manifest_preserves_tiles(tmp_path):
    tiles = [{"tile_id": f"tile-{index}"} for index in range(303)]
    source = tmp_path / "dry_run.json"
    source.write_text(
        json.dumps(
            {
                "status": "dry_run_only_not_authorized_for_global_production",
                "active_tile_count": 303,
                "tiles": tiles,
            }
        )
    )
    promoted = authorize_candidate_manifest(source)
    assert promoted["status"] == "authorized_candidate_intermediate_production"
    assert promoted["tiles"] == tiles
    assert promoted["source_dry_run_sha256"]
