import xarray as xr

from vic_parameter.vegetation_qa import vegetation_field_report


def test_vegetation_physics_gate():
    field = xr.DataArray([0.2, 1.1], dims="cell")
    report = vegetation_field_report(field, variable="albedo_wsa")
    assert report["outside_physical_range_cells"] == 1
    assert not report["physics_pass"]
