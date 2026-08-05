import hashlib

from vic_parameter.soil.inventory import inventory_paths


def test_inventory_records_size_and_checksum(tmp_path):
    source = tmp_path / "source.bin"
    source.write_bytes(b"soil")
    record = inventory_paths([source])[0]
    assert record["size_bytes"] == 4
    assert record["sha256"] == hashlib.sha256(b"soil").hexdigest()
