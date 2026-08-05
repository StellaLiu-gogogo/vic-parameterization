import numpy as np
import xarray as xr

from vic_parameter.soil.production_tiles import active_tile_manifest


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
