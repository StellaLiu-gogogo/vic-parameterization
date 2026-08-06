#!/usr/bin/env python3
"""Summarize immutable per-tile raw-HDF audits for one year."""

from __future__ import annotations

import argparse
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--year", type=int, required=True)
    parser.add_argument("--tile-list", type=Path, required=True)
    parser.add_argument("--audit-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    tiles = [line.strip() for line in args.tile_list.read_text().splitlines() if line.strip()]
    reports = []
    failures = []
    for tile in tiles:
        path = args.audit_dir / f"MCD43A3_{args.year}_{tile}_raw_hdf_readability_sha256.json"
        if not path.is_file():
            failures.append({"tile": tile, "error": "missing audit report"})
            continue
        try:
            report = json.loads(path.read_text())
            if report.get("year") != args.year or report.get("tile") != tile:
                raise ValueError("year/tile mismatch")
            if report.get("complete") is not True:
                failures.append({"tile": tile, "error": "tile audit incomplete"})
            reports.append(report)
        except Exception as error:
            failures.append({"tile": tile, "error": repr(error)})
    payload = {
        "schema_version": 1,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "product": "MCD43A3",
        "year": args.year,
        "expected_tile_count": len(tiles),
        "complete_tile_count": sum(r.get("complete") is True for r in reports),
        "audited_hdf_count": sum(r.get("audited_count", 0) for r in reports),
        "audited_bytes": sum(r.get("audited_bytes", 0) for r in reports),
        "failures": failures,
    }
    payload["complete"] = payload["complete_tile_count"] == len(tiles) and not failures
    if args.output.exists():
        raise FileExistsError(f"Refusing to overwrite {args.output}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_name(f".{args.output.name}.{uuid.uuid4().hex}.tmp")
    temporary.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    temporary.replace(args.output)
    print(json.dumps(payload, sort_keys=True))
    if not payload["complete"]:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
