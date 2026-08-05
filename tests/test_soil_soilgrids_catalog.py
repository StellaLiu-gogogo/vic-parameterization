import pytest

from vic_parameter.soil.soilgrids_catalog import (
    required_layer_manifest,
    rewrite_master_vrt_for_remote_tiles,
    vrt_url,
)


def test_required_mean_predictors_have_24_layers():
    layers = required_layer_manifest()
    assert len(layers) == 24
    assert layers[0]["layer_name"] == "sand_0-5cm_mean"
    assert layers[-1]["layer_name"] == "bdod_100-200cm_mean"


def test_vrt_url_matches_official_layout():
    assert vrt_url("clay", "15-30cm", "Q0.95") == (
        "https://files.isric.org/soilgrids/latest/data/clay/clay_15-30cm_Q0.95.vrt"
    )


def test_catalog_rejects_unknown_depth():
    with pytest.raises(ValueError, match="depth"):
        vrt_url("sand", "0-30cm")


def test_rewrite_master_vrt_uses_absolute_vsicurl_paths(tmp_path):
    source = tmp_path / "remote.vrt"
    destination = tmp_path / "local.vrt"
    source.write_text(
        '<SourceFilename relativeToVRT="1">./sand_0-5cm_mean/tile/a.tif</SourceFilename>\n',
        encoding="utf-8",
    )
    rewrite_master_vrt_for_remote_tiles(source, destination, "sand")
    result = destination.read_text(encoding="utf-8")
    assert 'relativeToVRT="0"' in result
    assert "/vsicurl/https://files.isric.org/soilgrids/latest/data/sand/" in result
