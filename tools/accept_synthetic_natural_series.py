#!/usr/bin/env python3
"""Aggregate synthetic-natural annual QA records."""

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
    records = []
    for year in range(2003, 2023):
        path = args.root / f"annual_{year}.json"
        record = json.loads(path.read_text())
        if year == 2015:
            corrected = json.loads((args.root / "annual_2015_corrected_qa.json").read_text())
            record["maximum_cv_closure_error"] = corrected["maximum_valid_footprint_cv_closure_error"]
            record["original_summary_qa_mask_rejected"] = True
        if record["maximum_cv_closure_error"] > 3e-7 or record["maximum_urban_change"] != 0:
            raise ValueError(f"QA failed for {year}")
        records.append(record)
    report = {
        "status": "passed_sensitivity_product_generation_qa",
        "role": "synthetic sensitivity only; not observational reconstruction or main product",
        "definition_document": "docs/HumanImpact_synthetic_natural敏感性版说明.md",
        "records": records,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
