import json
import sys

import netCDF4
import numpy as np
import rasterio
from rasterio.transform import from_bounds

from tools import build_routing_mainstem_30s


def test_mainstem_builder_end_to_end_on_synthetic_grid(tmp_path, monkeypatch):
    domain_path = tmp_path / "domain.nc"
    direction_path = tmp_path / "direction.tif"
    accumulation_path = tmp_path / "accumulation.tif"
    output_path = tmp_path / "routing.nc"
    report_path = tmp_path / "report.json"

    with netCDF4.Dataset(domain_path, "w") as domain:
        domain.createDimension("lat", 2)
        domain.createDimension("lon", 3)
        domain.createVariable("lat", "f8", ("lat",))[:] = [-0.5, 0.5]
        domain.createVariable("lon", "f8", ("lon",))[:] = [-1.0, 0.0, 1.0]
        domain.createVariable("mask", "i1", ("lat", "lon"))[:] = 1

    direction = np.zeros((20, 30), dtype=np.uint8)
    accumulation = np.ones((20, 30), dtype=np.uint32)
    # Northern coarse row, western cell: choose its east-edge anchor and cross.
    accumulation[5, 9] = 100
    direction[5, 9] = 1
    profile = {
        "driver": "GTiff",
        "height": 20,
        "width": 30,
        "count": 1,
        "transform": from_bounds(-1.5, -1.0, 1.5, 1.0, 30, 20),
        "crs": "EPSG:4326",
    }
    with rasterio.open(direction_path, "w", dtype="uint8", nodata=255, **profile) as dst:
        dst.write(direction, 1)
    with rasterio.open(
        accumulation_path, "w", dtype="uint32", nodata=4294967295, **profile
    ) as dst:
        dst.write(accumulation, 1)

    monkeypatch.setattr(
        sys,
        "argv",
        [
            "build_routing_mainstem_30s.py",
            "--direction",
            str(direction_path),
            "--accumulation",
            str(accumulation_path),
            "--domain",
            str(domain_path),
            "--output",
            str(output_path),
            "--report",
            str(report_path),
            "--coarse-block-rows",
            "1",
        ],
    )
    build_routing_mainstem_30s.main()

    with netCDF4.Dataset(output_path) as routing:
        downstream_id = np.ma.filled(routing["downstream_id"][:], -1)
        downstream = np.ma.filled(routing["downstream"][:], -1)
        assert downstream_id[1, 0] == 4
        assert downstream[1, 0] == 5
        assert routing.scope.startswith("topology-only")
    report = json.loads(report_path.read_text())
    assert report["active_cells"] == 6
    assert report["status_counts"]["crossed_to_active_coarse_cell"] == 1
