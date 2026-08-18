import importlib.util
from pathlib import Path


SCRIPT = Path(__file__).parents[1] / "tools" / "audit_version_a_gate_i.py"
SPEC = importlib.util.spec_from_file_location("audit_version_a_gate_i", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MODULE)


def fixtures():
    classes = [
        {"id": index, "kind": "natural", "name": f"class {index}"}
        for index in range(1, 17)
    ]
    classes[10].update(kind="reserved_empty", current_coverage=0)
    classes[11]["name"] = "rainfed crop"
    classes[12]["name"] = "urban"
    classes[13]["name"] = "irrigated non-paddy crop"
    classes[14]["name"] = "irrigated paddy crop"
    classes[15].update(kind="bare", must_be_last=True)
    schema = {"nvegtypes": 16, "nbare": 1, "classes": classes}
    contract = {"irrigation": {"veg_class": [14, 15], "paddy": [0, 1], "rainfed_class_excluded": 12}}
    annual = [{"status": "pass", "year": year, "valid_cells": 10} for year in range(2003, 2023)]
    forcing = {"status": "technical_QA_pass", "years": [2003, 2022], "expected_active_cells": 10,
               "maximum_cv_closure_error": 1e-7, "annual_manifests": annual}
    union = {"status": "pass", "classes": list(range(1, 17)), "union_positive_cells_by_class": [1] * 10 + [0] + [1] * 5,
             "cells_requiring_future_class_preallocation": 3}
    baseline = {"status": "pass", "years": [{"natural_barren_fallback_cells": 2, "crop_from_numerical_barren_mha": 0.1} for _ in range(20)]}
    barren_crop = {"status": "pass", "maximum_barren_residual_error": 0, "union_cells": 2}
    inventory = {"entries": [{"references_in_current_config": True, "netcdf": {"irrigation_contract_checks": {"eligible_as_16class_source": False}}}]}
    return schema, contract, forcing, union, baseline, barren_crop, inventory


def test_gate_i_reports_known_evidence_gaps_and_legacy_irrigation_failure():
    reports = MODULE.audit(*fixtures())
    statuses = {item["id"]: item["status"] for item in reports}
    assert len(reports) == 15
    assert statuses["I-04"] == "fail"
    assert statuses["I-06"] == "pass"
    assert statuses["I-08"] == "pending"
    assert statuses["I-12"] == "pass"


def test_gate_i_accepts_eligible_irrigation_mapping():
    data = list(fixtures())
    data[-1]["entries"][0]["netcdf"]["irrigation_contract_checks"]["eligible_as_16class_source"] = True
    reports = MODULE.audit(*data)
    assert {item["id"]: item["status"] for item in reports}["I-04"] == "pass"
