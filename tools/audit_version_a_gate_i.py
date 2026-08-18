#!/usr/bin/env python3
"""Summarize Version-A Gate-I evidence without rescanning production NetCDFs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


CHECK_IDS = [f"I-{index:02d}" for index in range(1, 16)]


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def result(check_id: str, status: str, summary: str, evidence: list[str]) -> dict[str, Any]:
    if status not in {"pass", "fail", "pending"}:
        raise ValueError(f"invalid status {status}")
    return {"id": check_id, "status": status, "summary": summary, "evidence": evidence}


def referenced_irrigation_checks(inventory: dict[str, Any]) -> list[dict[str, Any]]:
    checks = []
    for entry in inventory.get("entries", []):
        audit = entry.get("netcdf", {}).get("irrigation_contract_checks")
        if entry.get("references_in_current_config") and audit is not None:
            checks.append(audit)
    return checks


def audit(
    schema: dict[str, Any],
    contract: dict[str, Any],
    forcing: dict[str, Any],
    union: dict[str, Any],
    baseline: dict[str, Any],
    barren_crop: dict[str, Any],
    irrigation_inventory: dict[str, Any],
) -> list[dict[str, Any]]:
    classes = schema.get("classes", [])
    ids = [item.get("id") for item in classes]
    union_classes = union.get("classes")
    checks: list[dict[str, Any]] = []
    checks.append(result("I-01", "pass" if ids == list(range(1, 17)) and union_classes == ids else "fail",
                         "Schema and dynamic-union class axes must both be ordered 1..16.", ["schema", "dynamic_union"]))
    bare_ok = schema.get("nvegtypes") == 16 and schema.get("nbare") == 1 and classes[-1].get("id") == 16 and classes[-1].get("must_be_last") is True
    checks.append(result("I-02", "pass" if bare_ok else "fail", "Class 16 must be the final bare class with Nbare=1.", ["schema"]))
    semantics_ok = (
        classes[10].get("kind") == "reserved_empty"
        and classes[10].get("current_coverage") == 0
        and [classes[i].get("name") for i in (11, 12, 13, 14)]
        == ["rainfed crop", "urban", "irrigated non-paddy crop", "irrigated paddy crop"]
        and union.get("union_positive_cells_by_class", [None] * 16)[10] == 0
    )
    checks.append(result("I-03", "pass" if semantics_ok else "fail", "Locked management semantics and empty class 11 are represented in schema and union evidence.", ["schema", "dynamic_union"]))
    irrigation = contract.get("irrigation", {})
    mapping_contract_ok = irrigation.get("veg_class") == [14, 15] and irrigation.get("paddy") == [0, 1] and irrigation.get("rainfed_class_excluded") == 12
    referenced = referenced_irrigation_checks(irrigation_inventory)
    mapping_file_ok = bool(referenced) and all(item.get("eligible_as_16class_source") is True for item in referenced)
    i04_status = "pass" if mapping_contract_ok and mapping_file_ok else "fail" if referenced else "pending"
    checks.append(result("I-04", i04_status, "The current configuration must reference an irrigation file eligible for the 16-class mapping.", ["contract", "irrigation_inventory"]))
    annual = forcing.get("annual_manifests", [])
    forcing_pass = forcing.get("status") == "technical_QA_pass" and len(annual) == 20 and all(item.get("status") == "pass" for item in annual)
    checks.append(result("I-05", "pass" if forcing_pass else "fail", "Accepted annual forcing builders enforce finite, nonnegative Cv; closure bounds each fraction.", ["forcing_acceptance"]))
    closure = forcing.get("maximum_cv_closure_error")
    closure_ok = forcing_pass and isinstance(closure, (int, float)) and closure <= 2e-6
    checks.append(result("I-06", "pass" if closure_ok else "fail", f"Maximum recorded annual closure error is {closure!r}; tolerance is 2e-6.", ["forcing_acceptance"]))
    expected = forcing.get("expected_active_cells")
    coverage_ok = forcing_pass and all(item.get("valid_cells") == expected for item in annual)
    checks.append(result("I-07", "pending" if coverage_ok else "fail", "Active-cell counts agree, but fill-value and inactive-mask identity are not recorded in the acceptance manifest.", ["forcing_acceptance"]))
    checks.append(result("I-08", "pending", "Cv16 files contain Nveg, but no accepted manifest directly compares it with the full-period non-bare allocation union.", ["dynamic_union", "barren_baseline"]))
    union_ok = union.get("status") == "pass" and union.get("cells_requiring_future_class_preallocation", 0) > 0
    checks.append(result("I-09", "pending" if union_ok else "fail", "The required union is quantified, but no assembled parameter bundle exists to prove that it is preallocated.", ["dynamic_union", "contract"]))
    years_ok = forcing.get("years") == [2003, 2022] and [item.get("year") for item in annual] == list(range(2003, 2023))
    checks.append(result("I-10", "pass" if forcing_pass and years_ok else "fail", "All 20 yearly forcing records are present and technically accepted; runtime cross-file identity remains Gate R.", ["forcing_acceptance"]))
    checks.append(result("I-11", "pending", "The approved scientific definition excludes raw water, but this manifest set does not retain a direct raw-class-0 accounting check.", ["barren_baseline"]))
    baseline_years = baseline.get("years", [])
    fallback_ok = baseline.get("status") == "pass" and len(baseline_years) == 20 and all(item.get("natural_barren_fallback_cells", 0) > 0 for item in baseline_years)
    residual_ok = barren_crop.get("status") == "pass" and barren_crop.get("maximum_barren_residual_error") == 0
    checks.append(result("I-12", "pass" if fallback_ok and residual_ok else "fail", "The numerical-barren baseline and evidence-based crop residual both pass their dedicated audits.", ["barren_baseline", "barren_crop_spatial_qa"]))
    provenance_ok = fallback_ok and all("crop_from_numerical_barren_mha" in item for item in baseline_years) and barren_crop.get("union_cells", 0) > 0
    checks.append(result("I-13", "pass" if provenance_ok else "fail", "Fallback and crop-from-barren counts, areas and union footprint are archived.", ["barren_baseline", "barren_crop_spatial_qa"]))
    checks.append(result("I-14", "pending" if union.get("status") == "pass" else "fail", "Annual union diagnostics exist, but zero positivity outside an assembled static allocation cannot yet be tested.", ["dynamic_union", "contract"]))
    checks.append(result("I-15", "pending", "Crop-from-barren area is archived, but a complete annual natural/crop/urban/barren reconciliation ledger is not identified.", ["barren_crop_spatial_qa"]))
    if [item["id"] for item in checks] != CHECK_IDS:
        raise AssertionError("Gate-I checks are incomplete or out of order")
    return checks


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--schema", type=Path, required=True)
    parser.add_argument("--contract", type=Path, required=True)
    parser.add_argument("--forcing-acceptance", type=Path, required=True)
    parser.add_argument("--dynamic-union", type=Path, required=True)
    parser.add_argument("--barren-baseline", type=Path, required=True)
    parser.add_argument("--barren-crop-spatial-qa", type=Path, required=True)
    parser.add_argument("--irrigation-inventory", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"refusing to overwrite {args.output}")
    inputs = {
        "schema": args.schema,
        "contract": args.contract,
        "forcing_acceptance": args.forcing_acceptance,
        "dynamic_union": args.dynamic_union,
        "barren_baseline": args.barren_baseline,
        "barren_crop_spatial_qa": args.barren_crop_spatial_qa,
        "irrigation_inventory": args.irrigation_inventory,
    }
    reports = audit(*(read_json(path) for path in inputs.values()))
    counts = {status: sum(item["status"] == status for item in reports) for status in ("pass", "fail", "pending")}
    payload = {
        "schema_version": 1,
        "gate": "I",
        "status": "pass" if counts == {"pass": 15, "fail": 0, "pending": 0} else "not_accepted",
        "release_label": "interface_candidate" if counts["fail"] == 0 and counts["pending"] == 0 else "pre_interface_candidate",
        "counts": counts,
        "checks": reports,
        "inputs": {name: str(path.resolve()) for name, path in inputs.items()},
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
