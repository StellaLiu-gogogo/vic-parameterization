#!/usr/bin/env python3
"""Aggregate annual Version-A land-use forcing manifests."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--expected-active-cells", type=int, required=True)
    parser.add_argument("--filename-template", default="coverage_VersionA_v4_{year}.json")
    parser.add_argument("--scientific-definition", default="Version-A v4 fixed climatological natural donor with annual Candidate-L crop")
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"refusing to overwrite {args.output}")
    records = []
    for year in range(2003, 2023):
        path = args.root / args.filename_template.format(year=year)
        record = json.loads(path.read_text(encoding="utf-8"))
        if record["status"] != "pass" or record["year"] != year:
            raise RuntimeError(f"invalid annual forcing manifest: {path}")
        if record["valid_cells"] != args.expected_active_cells:
            raise RuntimeError(f"{year}: incomplete canonical domain coverage")
        if record["maximum_cv_closure_error"] > 2e-6:
            raise RuntimeError(f"{year}: closure tolerance exceeded")
        if not Path(record["output"]).exists():
            raise FileNotFoundError(record["output"])
        records.append(record)
    payload = {
        "schema_version": 1,
        "status": "technical_QA_pass",
        "scientific_definition": args.scientific_definition,
        "expected_active_cells": args.expected_active_cells,
        "years": [2003, 2022],
        "maximum_cv_closure_error": max(record["maximum_cv_closure_error"] for record in records),
        "annual_manifests": records,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
