#!/usr/bin/env python3
"""Build and dry-run an immutable raw-HDF cleanup candidate for one year."""

from __future__ import annotations

import argparse
import hashlib
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path


def sha256(path: Path, block_size: int = 8 * 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(block_size):
            digest.update(block)
    return digest.hexdigest()


def load_complete(path: Path, label: str) -> dict:
    payload = json.loads(path.read_text())
    if payload.get("complete") is not True:
        raise ValueError(f"{label} is not complete: {path}")
    return payload


def write_atomic(payload: dict, output: Path) -> None:
    if output.exists():
        raise FileExistsError(f"Refusing to overwrite {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_name(f".{output.name}.{uuid.uuid4().hex}.tmp")
    temporary.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    temporary.replace(output)


def build(year: int, root: Path) -> tuple[dict, dict]:
    verification = root / "manifests/verification/global_albedo_2003_2022"
    raw_audit = verification / "raw_hdf_audit"
    summary = load_complete(
        raw_audit / f"MCD43A3_{year}_raw_hdf_readability_sha256_audit.json",
        "raw HDF audit",
    )
    download = load_complete(
        verification / "downloads" / f"MCD43A3_{year}_all_tiles_audit.json",
        "download audit",
    )
    cleanup = json.loads(
        (verification / "cleanup" / f"MCD43A3_{year}_cleanup_eligibility.json").read_text()
    )
    if cleanup.get("eligible_for_raw_hdf_cleanup") is not True:
        raise ValueError("legacy cleanup eligibility did not pass")

    tile_reports = sorted(raw_audit.glob(
        f"MCD43A3_{year}_h??v??_raw_hdf_readability_sha256.json"
    ))
    if len(tile_reports) != 288:
        raise ValueError(f"Expected 288 raw audit reports, found {len(tile_reports)}")
    files = []
    for report_path in tile_reports:
        report = load_complete(report_path, "tile raw HDF audit")
        files.extend({
            "path": item["path"],
            "size_bytes": item["size_bytes"],
            "sha256": item["sha256"],
        } for item in report["files"])
    files.sort(key=lambda item: item["path"])
    paths = [item["path"] for item in files]
    if len(paths) != len(set(paths)):
        raise ValueError("Duplicate raw HDF paths in candidate")
    if len(files) != summary["audited_hdf_count"]:
        raise ValueError("Raw HDF count differs from annual audit")
    total_bytes = sum(item["size_bytes"] for item in files)
    if total_bytes != summary["audited_bytes"] or total_bytes != download["actual_bytes"]:
        raise ValueError("Raw HDF bytes differ between audit and download report")

    mosaic = root / "work/modis_regrid/global_albedo_2003_2022/mosaic" / f"MCD43A3_{year}_global_monthly.nc"
    retained = {
        "global_monthly_mosaic": {
            "path": str(mosaic.resolve()),
            "size_bytes": mosaic.stat().st_size,
            "sha256": sha256(mosaic),
        },
        "mosaic_report": str((verification / "mosaic" / f"MCD43A3_{year}_global_monthly.json").resolve()),
        "coverage_qa_report": str((verification / "mosaic" / f"MCD43A3_{year}_global_qa.json").resolve()),
        "physical_qa_report": str((verification / "mosaic" / f"MCD43A3_{year}_global_physical_qa.json").resolve()),
        "raw_hdf_audit": str((raw_audit / f"MCD43A3_{year}_raw_hdf_readability_sha256_audit.json").resolve()),
    }
    for key, path in retained.items():
        if key != "global_monthly_mosaic" and not Path(path).is_file():
            raise FileNotFoundError(path)

    candidate = {
        "schema_version": 1,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "action": "candidate_only_no_deletion_performed",
        "product": "MCD43A3",
        "year": year,
        "eligible_for_raw_hdf_cleanup": True,
        "raw_hdf_count": len(files),
        "raw_hdf_bytes": total_bytes,
        "retained_products": retained,
        "raw_hdf_files": files,
    }

    changed = []
    missing = []
    for item in files:
        path = Path(item["path"])
        if not path.is_file():
            missing.append(str(path))
        elif path.stat().st_size != item["size_bytes"]:
            changed.append({
                "path": str(path), "expected": item["size_bytes"],
                "actual": path.stat().st_size,
            })
    dry_run = {
        "schema_version": 1,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "action": "dry_run_only_no_deletion_performed",
        "product": "MCD43A3",
        "year": year,
        "candidate_hdf_count": len(files),
        "candidate_bytes": total_bytes,
        "missing": missing,
        "size_changed": changed,
        "passed": not missing and not changed,
    }
    return candidate, dry_run


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--year", type=int, required=True)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--dry-run-report", type=Path, required=True)
    args = parser.parse_args()
    candidate, dry_run = build(args.year, args.root.resolve())
    write_atomic(candidate, args.candidate)
    write_atomic(dry_run, args.dry_run_report)
    print(json.dumps(dry_run, sort_keys=True))
    if not dry_run["passed"]:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
