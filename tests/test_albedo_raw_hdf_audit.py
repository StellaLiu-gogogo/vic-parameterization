import json

from tools.summarize_albedo_raw_hdf_audit import main


def test_summary_requires_every_complete_tile(tmp_path, monkeypatch):
    tiles = tmp_path / "tiles.txt"
    tiles.write_text("h00v08\nh01v08\n")
    audit = tmp_path / "audit"
    audit.mkdir()
    for tile in ("h00v08", "h01v08"):
        (audit / f"MCD43A3_2007_{tile}_raw_hdf_readability_sha256.json").write_text(
            json.dumps({"year": 2007, "tile": tile, "complete": True,
                        "audited_count": 365, "audited_bytes": 10})
        )
    output = tmp_path / "summary.json"
    monkeypatch.setattr("sys.argv", ["summary", "--year", "2007", "--tile-list",
                        str(tiles), "--audit-dir", str(audit), "--output", str(output)])
    main()
    payload = json.loads(output.read_text())
    assert payload["complete"] is True
    assert payload["complete_tile_count"] == 2
    assert payload["audited_hdf_count"] == 730
