from pathlib import Path

import numpy as np
import pytest

from vic_parameter.soil.legacy_nijssen import (
    audit_layer_construction,
    compare_parameter_tables,
    expand_compact_header,
    read_compact_rows,
    read_rows,
)


SOURCE_ROOT = Path("/lustre/backup/WUR/ESG/dropp001/Data/Primary/Nijssen2001")


def test_historical_header_expands_to_53_fields():
    names = expand_compact_header(SOURCE_ROOT / "2deg/world.soil.parameter.hdr")
    assert len(names) == 53
    assert names[27:33] == (
        "bubble[1]",
        "bubble[2]",
        "bubble[3]",
        "quartz[1]",
        "quartz[2]",
        "quartz[3]",
    )
    assert names[-1] == "frozen_flag"


def test_read_first_historical_row():
    rows = read_rows(
        SOURCE_ROOT / "0.5deg/global_soil_param_new",
        SOURCE_ROOT / "2deg/world.soil.parameter.hdr",
        max_rows=1,
    )
    assert rows.shape == (1,)
    assert rows["lat"][0] == 83.25
    assert rows["lon"][0] == -43.25
    assert rows["d4"][0] == 1.322


def test_layer_audit_recovers_fixed_storage_rule_from_real_rows():
    rows = read_rows(
        SOURCE_ROOT / "0.5deg/global_soil_param_new",
        SOURCE_ROOT / "2deg/world.soil.parameter.hdr",
        max_rows=100,
    )
    report = audit_layer_construction(rows)
    assert report["layer2_layer3_exact_equality_fraction"]["Ksat"] == 1.0
    assert report["layer3_saturated_storage_mm"]["fraction_within_0p1_mm_of_100"] == 1.0


def test_compare_parameter_tables_separates_rounding_from_change(tmp_path):
    header = tmp_path / "header.txt"
    before_path = tmp_path / "before.txt"
    after_path = tmp_path / "after.txt"
    header.write_text("gridcell lat lon value\n", encoding="utf-8")
    before_path.write_text("1 10 20 5\n2 11 21 6\n", encoding="utf-8")
    after_path.write_text("1 10 20 5.004\n2 11 21 8\n", encoding="utf-8")
    before = read_compact_rows(before_path, header)
    after = read_compact_rows(after_path, header)
    report = compare_parameter_tables(before, after)
    assert report["fields"]["value"]["changed_count"] == 1
    assert report["fields"]["value"]["changed_fraction"] == pytest.approx(0.5)


def test_compare_parameter_tables_rejects_misaligned_coordinates():
    dtype = [("gridcell", "f8"), ("lat", "f8"), ("lon", "f8")]
    before = np.array([(1, 10, 20)], dtype=dtype)
    after = np.array([(2, 10, 20)], dtype=dtype)
    with pytest.raises(ValueError, match="gridcell"):
        compare_parameter_tables(before, after)
