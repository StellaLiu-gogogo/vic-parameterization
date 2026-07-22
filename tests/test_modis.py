import pytest

from vic_parameter.modis.inventory import (
    _nominal_datetime,
    _parse_entry,
    _science_url,
    _tile_intersects_latitude,
)


def test_parse_cmr_entry():
    entry = {
        "id": "G123-LPCLOUD",
        "title": "MCD12Q1.A2003001.h10v08.061.example.hdf",
        "producer_granule_id": "MCD12Q1.A2003001.h10v08.061.example.hdf",
        "time_start": "2003-01-01T00:00:00.000Z",
        "granule_size": "12.5",
        "links": [{"href": "https://example/MCD12Q1.A2003001.h10v08.061.example.hdf"}],
    }
    granule = _parse_entry("MCD12Q1", entry)
    assert granule.year == 2003
    assert granule.doy == 1
    assert granule.tile == "h10v08"
    assert granule.size_bytes == 13_107_200
    assert _nominal_datetime(granule).isoformat() == "2003-01-01T00:00:00+00:00"


def test_science_link_must_be_unique():
    with pytest.raises(ValueError):
        _science_url([])


def test_https_is_preferred_over_s3():
    https = "https://example/file.hdf"
    assert _science_url([{"href": "s3://bucket/file.hdf"}, {"href": https}]) == https


def test_vertical_tile_latitude_intersection():
    assert _tile_intersects_latitude("h18v00", -56, 84)
    assert _tile_intersects_latitude("h18v14", -56, 84)
    assert not _tile_intersects_latitude("h18v15", -56, 84)
