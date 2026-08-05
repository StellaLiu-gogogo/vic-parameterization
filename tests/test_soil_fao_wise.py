import numpy as np
import xarray as xr

from vic_parameter.soil.fao_wise import audit_prior_tile, build_prior_tile


def test_build_prior_tile_uses_fixed_storage_third_layer(monkeypatch, tmp_path):
    values = {
        "Sand30": 82.0,
        "Sand100": 82.0,
        "Silt30": 12.0,
        "Silt100": 12.0,
        "Clay30": 6.0,
        "Clay100": 6.0,
        "BulkDens30": 1.4,
        "BulkDens100": 1.5,
    }

    def fake_read(_archive, member, **_kwargs):
        return np.full((1, 1), values[member])

    monkeypatch.setattr("vic_parameter.soil.fao_wise._read_archive_surface", fake_read)
    domain = xr.Dataset(
        {"mask": (("lat", "lon"), [[1]])}, coords={"lat": [0.0], "lon": [0.0]}
    )
    result = build_prior_tile(
        tmp_path / "unused.tar.gz",
        domain,
        output_rows=slice(0, 1),
        output_columns=slice(0, 1),
    )
    assert result.sizes["nlayer"] == 3
    assert result["Ksat"][2, 0, 0] == result["Ksat"][1, 0, 0]
    storage = result["depth"][2] * result["porosity"][2] * 1000
    np.testing.assert_allclose(storage, 100.0)
    assert result.attrs["not_a_complete_vic_parameter_file"] == "true"
    assert result["source_valid"].all()
    report = audit_prior_tile(result)
    assert report["structural_ok"]
    assert report["completeness_status"] == "complete"
