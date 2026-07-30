"""Safe selective extraction and attribute audit for routing constraints."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import zipfile
from collections import Counter
from pathlib import Path, PurePosixPath
from typing import Iterable

import shapefile
from pyproj import CRS


BASIN_REGIONS = ("af", "ar", "as", "au", "eu", "gr", "na", "sa", "si")
BASIN_COMPONENTS = (".shp", ".dbf", ".shx", ".prj", ".cpg")
LAKE_COMPONENTS = (".shp", ".dbf", ".shx", ".prj", ".cpg")
BASIN_FIELDS = ("HYBAS_ID", "NEXT_DOWN", "ENDO", "COAST")


def safe_member_name(name: str) -> PurePosixPath:
    """Validate an archive member and return its normalized relative path."""
    path = PurePosixPath(name)
    if path.is_absolute() or not path.parts or ".." in path.parts:
        raise ValueError(f"unsafe archive member: {name!r}")
    if any(part in ("", ".") for part in path.parts):
        raise ValueError(f"non-normal archive member: {name!r}")
    return path


def selected_members(archive: zipfile.ZipFile, kind: str, region: str | None = None):
    """Return the exact minimal set of members required for one product."""
    selected = []
    basin_stem = f"hybas_{region}_lev12_v1c" if region else None
    lake_stem = "HydroLAKES_polys_v10"
    for info in archive.infolist():
        path = safe_member_name(info.filename)
        mode = info.external_attr >> 16
        if stat.S_ISLNK(mode):
            raise ValueError(f"symbolic link forbidden in archive: {info.filename}")
        name = path.name
        suffix = Path(name).suffix.lower()
        keep = False
        if kind == "basin":
            keep = (
                (Path(name).stem == basin_stem and suffix in BASIN_COMPONENTS)
                or name == "HydroBASINS_TechDoc_v1c.pdf"
            )
        elif kind == "lake":
            keep = (
                (Path(name).stem == lake_stem and suffix in LAKE_COMPONENTS)
                or name == "HydroLAKES_TechDoc_v10.pdf"
            )
        else:
            raise ValueError(f"unknown product kind: {kind}")
        if keep:
            selected.append(info)
    required = {".shp", ".dbf", ".shx", ".prj"}
    present = {Path(info.filename).suffix.lower() for info in selected}
    if not required <= present:
        raise ValueError(f"{kind} archive missing components: {sorted(required-present)}")
    return selected


def extract_selected_atomic(
    archive_path: Path,
    destination: Path,
    *,
    kind: str,
    region: str | None = None,
) -> list[Path]:
    """Extract selected files to a new directory, atomically and without overwrite."""
    if destination.exists():
        raise FileExistsError(f"refusing to overwrite destination: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(f".{destination.name}.tmp-{os.getpid()}")
    if temporary.exists():
        raise FileExistsError(f"staging directory already exists: {temporary}")
    temporary.mkdir()
    try:
        with zipfile.ZipFile(archive_path) as archive:
            members = selected_members(archive, kind, region)
            outputs = []
            for info in members:
                output = temporary / safe_member_name(info.filename).name
                with archive.open(info) as source, output.open("xb") as target:
                    shutil.copyfileobj(source, target, length=8 * 1024 * 1024)
                outputs.append(output)
        temporary.rename(destination)
        return [destination / path.name for path in outputs]
    except Exception:
        shutil.rmtree(temporary, ignore_errors=True)
        raise


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def validate_next_down_acyclic(
    basin_ids: Iterable[int], next_down: Iterable[int]
) -> dict:
    """Validate a million-node functional graph in O(n) time.

    Each node has at most one downstream edge.  State 0/1/2 means unseen,
    visiting and complete.  Terminal ID 0 is deliberately outside the graph.
    """
    ids = [int(value) for value in basin_ids]
    downstream = [int(value) for value in next_down]
    if len(ids) != len(downstream):
        raise ValueError("basin_ids and next_down lengths differ")
    if len(set(ids)) != len(ids):
        raise ValueError("basin IDs are not unique")
    index = {basin_id: position for position, basin_id in enumerate(ids)}
    state = bytearray(len(ids))
    maximum_path = 0
    for start in range(len(ids)):
        if state[start] == 2:
            continue
        path: list[int] = []
        current = start
        while current is not None and state[current] == 0:
            state[current] = 1
            path.append(current)
            target = downstream[current]
            if target == 0:
                current = None
            else:
                current = index.get(target)
                if current is None:
                    raise ValueError(f"NEXT_DOWN ID absent globally: {target}")
        if current is not None and state[current] == 1:
            cycle_start = path.index(current) if current in path else 0
            cycle_ids = [ids[position] for position in path[cycle_start:]]
            raise ValueError(f"cycle in NEXT_DOWN graph: {cycle_ids[:20]}")
        maximum_path = max(maximum_path, len(path))
        for position in path:
            state[position] = 2
    return {"nodes": len(ids), "acyclic": True, "maximum_walk_nodes": maximum_path}


def _field_names(reader: shapefile.Reader) -> list[str]:
    return [field[0] for field in reader.fields[1:]]


def _crs_report(shapefile_path: Path) -> dict:
    prj = shapefile_path.with_suffix(".prj")
    crs = CRS.from_wkt(prj.read_text(encoding="utf-8"))
    return {
        "wkt": crs.to_wkt(),
        "epsg": crs.to_epsg(),
        "is_geographic": crs.is_geographic,
    }


def audit_constraints(basin_shapes: Iterable[Path], lake_shape: Path) -> dict:
    """Audit nine level-12 basin layers and one HydroLAKES layer globally."""
    global_ids: set[int] = set()
    ordered_ids: list[int] = []
    next_down: list[int] = []
    regional = []
    terminals = Counter()
    reference_crs: CRS | None = None
    for path in basin_shapes:
        with shapefile.Reader(str(path)) as reader:
            fields = _field_names(reader)
            missing = set(BASIN_FIELDS) - set(fields)
            if missing:
                raise ValueError(f"{path.name} missing fields: {sorted(missing)}")
            local_ids: set[int] = set()
            local_terminal = Counter()
            count = 0
            for record in reader.iterRecords(fields=list(BASIN_FIELDS)):
                values = dict(zip(BASIN_FIELDS, record, strict=True))
                basin_id = int(values["HYBAS_ID"])
                downstream = int(values["NEXT_DOWN"])
                if basin_id <= 0 or basin_id in local_ids or basin_id in global_ids:
                    raise ValueError(f"invalid/duplicate HYBAS_ID {basin_id}")
                local_ids.add(basin_id)
                global_ids.add(basin_id)
                ordered_ids.append(basin_id)
                next_down.append(downstream)
                if int(values["ENDO"]) > 0:
                    terminal = "endorheic"
                elif int(values["COAST"]) > 0 or downstream == 0:
                    terminal = "coast_or_terminal"
                else:
                    terminal = "nonterminal"
                local_terminal[terminal] += 1
                terminals[terminal] += 1
                count += 1
        path_crs = CRS.from_wkt(
            path.with_suffix(".prj").read_text(encoding="utf-8")
        )
        if not path_crs.is_geographic:
            raise ValueError(f"{path.name} CRS is not geographic")
        if reference_crs is None:
            reference_crs = path_crs
        elif not path_crs.equals(reference_crs):
            raise ValueError(f"{path.name} CRS differs from other basin regions")
        regional.append(
            {
                "path": str(path),
                "records": count,
                "fields": fields,
                "crs": _crs_report(path),
                "terminal_classes": dict(local_terminal),
            }
        )
    missing_references = sorted(
        {value for value in next_down if value > 0 and value not in global_ids}
    )
    if missing_references:
        raise ValueError(
            f"{len(missing_references)} NEXT_DOWN IDs absent globally; "
            f"first={missing_references[:10]}"
        )
    graph_report = validate_next_down_acyclic(ordered_ids, next_down)

    with shapefile.Reader(str(lake_shape)) as reader:
        fields = _field_names(reader)
        id_field = next(
            (name for name in ("Hylak_id", "HYLAK_ID", "Hylak_ID") if name in fields),
            None,
        )
        if id_field is None:
            raise ValueError("HydroLAKES missing lake ID field")
        lake_ids: set[int] = set()
        for record in reader.iterRecords(fields=[id_field]):
            lake_id = int(record[0])
            if lake_id <= 0 or lake_id in lake_ids:
                raise ValueError(f"invalid/duplicate lake ID {lake_id}")
            lake_ids.add(lake_id)
    lake_crs = CRS.from_wkt(
        lake_shape.with_suffix(".prj").read_text(encoding="utf-8")
    )
    if not lake_crs.is_geographic:
        raise ValueError("HydroLAKES CRS is not geographic")

    return {
        "hydrobasins": {
            "regions": regional,
            "records": len(global_ids),
            "unique_ids": len(global_ids),
            "next_down_missing_global": 0,
            "next_down_graph": graph_report,
            "terminal_classes": dict(terminals),
        },
        "hydrolakes": {
            "path": str(lake_shape),
            "records": len(lake_ids),
            "unique_ids": len(lake_ids),
            "id_field": id_field,
            "fields": fields,
            "crs": _crs_report(lake_shape),
        },
    }


def write_json_new(path: Path, payload: dict) -> None:
    if path.exists():
        raise FileExistsError(f"refusing to overwrite manifest: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        json.dump(payload, stream, indent=2, ensure_ascii=False)
        stream.write("\n")
