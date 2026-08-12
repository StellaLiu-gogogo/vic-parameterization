#!/usr/bin/env python3
"""Atomically revise frozen albedo metadata while recording old and new hashes."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
from uuid import uuid4

import netCDF4


EXPECTED_OLD = {
    "dynamic": "9e27d6009bc62e592a7ce46d442d6fa86eb1c3570e1c681935ccc6820cac12ac",
    "static": "4ac17ad0bdbd28892e5e7638483e7577798e3c3473f0e425cd497e7a8adce46c",
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(8 * 1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def copy_fsync(source: Path, target: Path) -> None:
    with source.open("rb") as reader, target.open("xb") as writer:
        while block := reader.read(8 * 1024 * 1024):
            writer.write(block)
        writer.flush(); os.fsync(writer.fileno())


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dynamic", type=Path, required=True)
    parser.add_argument("--static", type=Path, required=True)
    parser.add_argument("--final-report", type=Path, required=True)
    parser.add_argument("--replacement-record", type=Path, required=True)
    args = parser.parse_args()
    if args.replacement_record.exists():
        raise FileExistsError("refusing to overwrite metadata replacement record")
    original_report = json.loads(args.final_report.read_text())
    if original_report.get("status") != "final_vic14_frozen_MODIS_observed_barren":
        raise ValueError("existing final report is not the approved frozen product")

    token = uuid4().hex; temporary: list[Path] = []; revisions = {}
    try:
        for kind, path in (("dynamic", args.dynamic), ("static", args.static)):
            old_hash = sha256(path)
            if old_hash != EXPECTED_OLD[kind]:
                raise IOError(f"unexpected pre-replacement checksum for {kind}: {old_hash}")
            tmp = path.with_name(f".{path.name}.{token}.metadata-revision.tmp")
            temporary.append(tmp); copy_fsync(path, tmp)
            with netCDF4.Dataset(tmp, "r+") as root:
                if root.getncattr("product_status") != "candidate_gapfilled_not_final":
                    raise ValueError(f"unexpected old product_status in {kind}")
                root.setncattr("product_status", "final_vic14_frozen")
                root.setncattr("scientific_decision", "MODIS-observed VIC class 14 barren selected; fixed 0.2 retained as sensitivity candidate")
                root.setncattr("formal_acceptance_report", str(args.final_report.resolve()))
                root.sync()
            with tmp.open("rb") as stream:
                os.fsync(stream.fileno())
            new_hash = sha256(tmp)
            if new_hash == old_hash:
                raise IOError(f"metadata revision did not alter checksum for {kind}")
            revisions[kind] = {"path": str(path.resolve()), "old_sha256": old_hash, "new_sha256": new_hash,
                               "old_product_status": "candidate_gapfilled_not_final", "new_product_status": "final_vic14_frozen"}
        # Both revised members are complete and independently verified before either replacement.
        for kind, path in (("dynamic", args.dynamic), ("static", args.static)):
            tmp = next(item for item in temporary if item.name.startswith(f".{path.name}."))
            os.replace(tmp, path)
        payload = {
            "status": "completed_atomic_metadata_revision",
            "reason": "align internal NetCDF status with approved frozen final product",
            "revisions": revisions,
            "unchanged_scientific_data": True,
            "original_final_report": str(args.final_report.resolve()),
        }
        args.replacement_record.parent.mkdir(parents=True, exist_ok=True)
        record_tmp = args.replacement_record.with_name(f".{args.replacement_record.name}.{token}.tmp")
        temporary.append(record_tmp); record_tmp.write_text(json.dumps(payload, indent=2) + "\n")
        os.replace(record_tmp, args.replacement_record)
    except BaseException:
        for path in temporary:
            path.unlink(missing_ok=True)
        raise
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
