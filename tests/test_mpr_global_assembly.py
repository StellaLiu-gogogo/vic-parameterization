import json

from netCDF4 import Dataset
import numpy as np

from vic_parameter.soil.mpr_global_assembly import (
    TILE_TO_VIC_2D,
    TILE_TO_VIC_3D,
    assemble_nauta_mpr_global_candidate,
)


def test_assemble_nauta_mpr_candidate_replaces_only_route_fields(tmp_path):
    lat = np.array([0.5, 1.5])
    lon = np.array([10.5, 11.5])
    active = np.array([[True, False], [False, False]])
    domain_path = tmp_path / "domain.nc"
    template_path = tmp_path / "template.nc"
    tile_root = tmp_path / "tiles"
    tile_root.mkdir()
    tile_path = tile_root / "tile.nc"
    manifest_path = tmp_path / "manifest.json"
    output_path = tmp_path / "candidate.nc"

    with Dataset(domain_path, "w") as root:
        root.createDimension("lat", 2)
        root.createDimension("lon", 2)
        root.createVariable("lat", "f8", ("lat",))[:] = lat
        root.createVariable("lon", "f8", ("lon",))[:] = lon
        root.createVariable("mask", "i1", ("lat", "lon"))[:] = active

    with Dataset(template_path, "w") as root:
        root.createDimension("nlayer", 3)
        root.createDimension("lat", 2)
        root.createDimension("lon", 2)
        root.createVariable("lat", "f8", ("lat",))[:] = lat
        root.createVariable("lon", "f8", ("lon",))[:] = lon
        root.createVariable("run_cell", "i4", ("lat", "lon"), fill_value=-9999)[:] = 0
        for name in set(TILE_TO_VIC_3D.values()) | {"phi_s"}:
            root.createVariable(name, "f8", ("nlayer", "lat", "lon"), fill_value=-9999)[:] = 99
        for name in TILE_TO_VIC_2D.values():
            root.createVariable(name, "f8", ("lat", "lon"), fill_value=-9999)[:] = 99
        root.createVariable("retained", "f8", ("lat", "lon"))[:] = 7

    with Dataset(tile_path, "w") as root:
        root.createDimension("nlayer", 3)
        root.createDimension("lat", 2)
        root.createDimension("lon", 2)
        root.createVariable("lat", "f8", ("lat",))[:] = lat
        root.createVariable("lon", "f8", ("lon",))[:] = lon
        root.createVariable("active_mask", "i1", ("lat", "lon"))[:] = active
        for index, name in enumerate(TILE_TO_VIC_3D, start=1):
            values = np.full((3, 2, 2), np.nan)
            values[:, 0, 0] = index
            root.createVariable(name, "f8", ("nlayer", "lat", "lon"), fill_value=np.nan)[:] = values
        for index, name in enumerate(TILE_TO_VIC_2D, start=20):
            values = np.full((2, 2), np.nan)
            values[0, 0] = index
            root.createVariable(name, "f8", ("lat", "lon"), fill_value=np.nan)[:] = values

    manifest_path.write_text(json.dumps({
        "active_tile_count": 1,
        "active_cell_count": 1,
        "tiles": [{
            "tile_id": "tile",
            "row_start": 0,
            "row_stop": 2,
            "column_start": 0,
            "column_stop": 2,
            "active_cell_count": 1,
        }],
    }))

    report = assemble_nauta_mpr_global_candidate(
        tile_root,
        manifest_path,
        template_path,
        domain_path,
        output_path,
        expected_tile_count=1,
        expected_active_cell_count=1,
    )

    assert report["active_cell_count"] == 1
    with Dataset(output_path) as root:
        root.set_auto_mask(False)
        assert np.array_equal(root.variables["run_cell"][:], active)
        assert np.all(root.variables["phi_s"][:, 0, 0] == 0)
        assert np.all(root.variables["phi_s"][:, 0, 1] == -9999)
        assert np.all(root.variables["depth"][:, 0, 0] == list(TILE_TO_VIC_3D).index("soil_depth") + 1)
        assert root.variables["elev"][0, 0] == list(TILE_TO_VIC_2D).index("elev") + 20
        assert np.all(root.variables["retained"][:] == 7)
        assert root.product_id == "nauta_mpr_reproduced_5m_candidate_v1"
