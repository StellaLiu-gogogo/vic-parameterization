import importlib.util
import json
from pathlib import Path

SCRIPT = (
    Path(__file__).parents[1] / "tools" / "audit_albedo_year_cleanup.py"
)
SPEC = importlib.util.spec_from_file_location("audit_albedo_year_cleanup", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
AUDIT = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(AUDIT)
report_is_complete = AUDIT.report_is_complete
tile_download_reports = AUDIT.tile_download_reports


def write_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload))


def test_tile_download_reports_excludes_annual_audit(tmp_path):
    write_json(tmp_path / "MCD43A3_2003_h00v08.json", {"complete": True})
    write_json(tmp_path / "MCD43A3_2003_h35v10.json", {"complete": True})
    write_json(
        tmp_path / "MCD43A3_2003_all_tiles_audit.json",
        {"complete": True},
    )
    write_json(tmp_path / "MCD43A3_2004_h00v08.json", {"complete": True})

    assert [path.name for path in tile_download_reports(tmp_path, 2003)] == [
        "MCD43A3_2003_h00v08.json",
        "MCD43A3_2003_h35v10.json",
    ]


def test_report_is_complete_requires_valid_true_flag(tmp_path):
    complete = tmp_path / "complete.json"
    incomplete = tmp_path / "incomplete.json"
    malformed = tmp_path / "malformed.json"
    write_json(complete, {"complete": True})
    write_json(incomplete, {"complete": False})
    malformed.write_text("{")

    assert report_is_complete(complete)
    assert not report_is_complete(incomplete)
    assert not report_is_complete(malformed)
