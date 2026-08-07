#!/usr/bin/env python3
"""Aggregate Version A Cv16 interface QA."""

import argparse
import json
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"refusing to overwrite {args.output}")
    records = [json.loads((args.root / f"annual_{year}.json").read_text()) for year in range(2003, 2023)]
    if max(record["maximum_cv_closure_error"] for record in records) > 3e-7:
        raise ValueError("Cv16 closure QA failed")
    report = {
        "status": "passed_Cv_Nveg_interface_QA_not_runnable_bundle",
        "class_contract": "manifests/human_impact/version_a_16class_contract.json",
        "bare_last": True,
        "records": records
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
