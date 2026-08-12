#!/usr/bin/env python3
"""Freeze audited VIC-14 MODIS-barren albedo candidates without overwriting."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
from uuid import uuid4


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(8 * 1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def copy_fsync(source: Path, target: Path) -> None:
    """Copy explicitly and force data to storage before checksum verification."""
    with source.open("rb") as reader, target.open("xb") as writer:
        while block := reader.read(8 * 1024 * 1024):
            writer.write(block)
        writer.flush()
        os.fsync(writer.fileno())


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dynamic-source", type=Path, required=True); parser.add_argument("--static-source", type=Path, required=True)
    parser.add_argument("--dynamic-output", type=Path, required=True); parser.add_argument("--static-output", type=Path, required=True)
    parser.add_argument("--audit", type=Path, required=True); parser.add_argument("--figures", type=Path, required=True)
    parser.add_argument("--supplemental-figures", type=Path, required=True); parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    if args.report.exists():
        raise FileExistsError("refusing to overwrite final albedo report")
    audit = json.loads(args.audit.read_text()); figures = json.loads(args.figures.read_text()); supplemental = json.loads(args.supplemental_figures.read_text())
    if audit.get("status") != "pass":
        raise ValueError("numerical audit did not pass")
    if figures.get("figure_count", 0) < 41 or supplemental.get("figure_count", 0) < 3:
        raise ValueError("acceptance figure inventory incomplete")
    token = uuid4().hex; temporary = []
    try:
        for source, target in ((args.dynamic_source, args.dynamic_output), (args.static_source, args.static_output)):
            target.parent.mkdir(parents=True, exist_ok=True)
            source_hash = sha256(source)
            if target.exists():
                if sha256(target) != source_hash:
                    raise IOError(f"existing final member differs from audited source: {target}")
                continue
            tmp = target.with_name(f".{target.name}.{token}.tmp")
            temporary.append(tmp); copy_fsync(source, tmp)
            if source_hash != sha256(tmp):
                raise IOError(f"copy checksum mismatch: {source}")
            os.replace(tmp, target)
        payload = {
            "status": "final_vic14_frozen_MODIS_observed_barren",
            "scientific_decision": "MODIS-observed class 14 selected; fixed 0.2 retained as sensitivity candidate",
            "dynamic": {"path": str(args.dynamic_output.resolve()), "sha256": sha256(args.dynamic_output)},
            "static": {"path": str(args.static_output.resolve()), "sha256": sha256(args.static_output)},
            "numerical_audit": str(args.audit.resolve()), "figure_inventory": str(args.figures.resolve()),
            "supplemental_figure_inventory": str(args.supplemental_figures.resolve()),
        }
        args.report.parent.mkdir(parents=True, exist_ok=True)
        tmp = args.report.with_name(f".{args.report.name}.{token}.tmp"); temporary.append(tmp)
        tmp.write_text(json.dumps(payload, indent=2) + "\n"); os.replace(tmp, args.report)
    except BaseException:
        for path in temporary:
            path.unlink(missing_ok=True)
        raise
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
