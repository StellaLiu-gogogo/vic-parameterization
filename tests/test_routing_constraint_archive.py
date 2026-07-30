from pathlib import Path
from zipfile import ZipFile, ZipInfo

import pytest
import shapefile
from pyproj import CRS

from vic_parameter.routing_constraint_archive import (
    audit_constraints,
    extract_selected_atomic,
    safe_member_name,
    selected_members,
    validate_next_down_acyclic,
    write_json_new,
)


def test_rejects_path_traversal_and_absolute_paths():
    for value in ("../x", "a/../../x", "/absolute/x"):
        with pytest.raises(ValueError, match="unsafe"):
            safe_member_name(value)


def test_selective_extract_and_refuse_overwrite(tmp_path):
    archive_path = tmp_path / "basin.zip"
    stem = "hybas_af_lev12_v1c"
    with ZipFile(archive_path, "w") as archive:
        for suffix in (".shp", ".dbf", ".shx", ".prj", ".cpg"):
            archive.writestr(stem + suffix, suffix)
        archive.writestr("hybas_af_lev11_v1c.shp", "not selected")
        archive.writestr("HydroBASINS_TechDoc_v1c.pdf", "pdf")
    destination = tmp_path / "out"
    outputs = extract_selected_atomic(
        archive_path, destination, kind="basin", region="af"
    )
    assert {path.name for path in outputs} == {
        stem + suffix for suffix in (".shp", ".dbf", ".shx", ".prj", ".cpg")
    } | {"HydroBASINS_TechDoc_v1c.pdf"}
    assert not (destination / "hybas_af_lev11_v1c.shp").exists()
    with pytest.raises(FileExistsError):
        extract_selected_atomic(
            archive_path, destination, kind="basin", region="af"
        )


def test_rejects_symlink(tmp_path):
    archive_path = tmp_path / "link.zip"
    with ZipFile(archive_path, "w") as archive:
        info = ZipInfo("hybas_af_lev12_v1c.shp")
        info.external_attr = (0o120777 << 16)
        archive.writestr(info, "target")
        for suffix in (".dbf", ".shx", ".prj"):
            archive.writestr("hybas_af_lev12_v1c" + suffix, suffix)
    with ZipFile(archive_path) as archive:
        with pytest.raises(ValueError, match="symbolic link"):
            selected_members(archive, "basin", "af")


def test_json_refuses_overwrite(tmp_path):
    output = tmp_path / "manifest.json"
    write_json_new(output, {"ok": True})
    with pytest.raises(FileExistsError):
        write_json_new(output, {"ok": False})


def _write_basin(path, rows):
    with shapefile.Writer(str(path), shapeType=shapefile.NULL) as writer:
        for name in ("HYBAS_ID", "NEXT_DOWN", "ENDO", "COAST"):
            writer.field(name, "N", decimal=0)
        for row in rows:
            writer.null()
            writer.record(*row)
    path.with_suffix(".prj").write_text(
        CRS.from_epsg(4326).to_wkt(), encoding="utf-8"
    )


def test_global_audit_allows_cross_region_next_down(tmp_path):
    first = tmp_path / "hybas_af_lev12_v1c.shp"
    second = tmp_path / "hybas_eu_lev12_v1c.shp"
    _write_basin(first, [(1, 2, 0, 0)])
    _write_basin(second, [(2, 0, 0, 1), (3, 0, 1, 0)])
    lake = tmp_path / "HydroLAKES_polys_v10.shp"
    with shapefile.Writer(str(lake), shapeType=shapefile.NULL) as writer:
        writer.field("Hylak_id", "N", decimal=0)
        writer.null()
        writer.record(99)
    lake.with_suffix(".prj").write_text(
        CRS.from_epsg(4326).to_wkt(), encoding="utf-8"
    )
    report = audit_constraints([first, second], lake)
    assert report["hydrobasins"]["records"] == 3
    assert report["hydrobasins"]["next_down_missing_global"] == 0
    assert report["hydrobasins"]["terminal_classes"]["endorheic"] == 1
    assert report["hydrolakes"]["unique_ids"] == 1


def test_next_down_graph_detects_cycle_and_missing_reference():
    report = validate_next_down_acyclic([1, 2, 3], [2, 3, 0])
    assert report["acyclic"]
    with pytest.raises(ValueError, match="cycle"):
        validate_next_down_acyclic([1, 2], [2, 1])
    with pytest.raises(ValueError, match="absent globally"):
        validate_next_down_acyclic([1], [99])


def test_next_down_graph_scales_linearly():
    size = 100_000
    ids = range(1, size + 1)
    downstream = list(range(2, size + 1)) + [0]
    report = validate_next_down_acyclic(ids, downstream)
    assert report == {
        "nodes": size,
        "acyclic": True,
        "maximum_walk_nodes": size,
    }
