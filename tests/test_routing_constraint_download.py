from pathlib import Path

import pytest

from tools.download_routing_constraints import entries, validate_existing


def test_config_entries_include_nine_regions_and_lakes():
    config = {
        "hydrobasins": {"regions": [{"code": str(i)} for i in range(9)]},
        "hydrolakes": {
            "dataset": "polygon",
            "url": "https://example/lakes.zip",
            "content_length_bytes": 123,
            "sha1": "abc",
        },
    }
    assert len(entries(config)) == 10
    assert entries(config)[-1]["dataset"] == "HydroLAKES"
    assert entries(config)[-1]["content_length_bytes"] == 123
    assert entries(config)[-1]["sha1"] == "abc"


def test_existing_archive_checks_size_and_sha1(tmp_path):
    archive = tmp_path / "archive.zip"
    archive.write_bytes(b"abc")
    result = validate_existing(
        archive,
        {
            "content_length_bytes": 3,
            "sha1": "a9993e364706816aba3e25717850c26c9cd0d89d",
        },
    )
    assert result["size_bytes"] == 3
    with pytest.raises(ValueError, match="size"):
        validate_existing(archive, {"content_length_bytes": 4})
