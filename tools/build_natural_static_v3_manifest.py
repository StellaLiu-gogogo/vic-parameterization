#!/usr/bin/env python3
"""Merge the v3 build/audit/preflight JSONs into the release manifest.

Reads, for each root variant, the build report written by
build_natural_static_bundle_v3_union.py, the acceptance audit written by
audit_natural_static_bundle_v3_union.py, and the VIC preflight JSON, and
writes manifests/verification/natural_bundle/natural_static_root_ab_bundles_v3.json
in the same spirit as the v2 manifest. Refuses to write if any input reports
a failure.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def load(path: str) -> dict:
    with open(path) as handle:
        return json.load(handle)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for variant in ("root-a", "root-b"):
        for kind in ("build", "audit", "preflight"):
            parser.add_argument(f"--{variant}-{kind}", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    manifest: dict = {"schema_version": 1, "bundles": {}, "inputs": {}}
    statuses = []
    for variant, label in (("root_a", "Root-A"), ("root_b", "Root-B")):
        build = load(getattr(args, f"{variant}_build"))
        audit = load(getattr(args, f"{variant}_audit"))
        preflight = load(getattr(args, f"{variant}_preflight"))
        statuses += [audit["status"], preflight["status"]]
        manifest["inputs"][f"{label} baseline (v2)"] = {
            "path": build["baseline"], "md5": build["baseline_md5"]}
        manifest["bundles"][label] = {
            "output": build["output"],
            "output_md5": build["output_md5"],
            "sidecar_union_tile_flags": build["sidecar"],
            "epsilon_cv": build["epsilon"],
            "fcanopy_floor": build["fcanopy_floor"],
            "new_tiles_total": build["new_tiles_total"],
            "new_tiles_per_class": build["new_tiles_per_class"],
            "cells_with_new_tiles": build["cells_with_new_tiles"],
            "max_new_tiles_per_cell": build["max_new_tiles_per_cell"],
            "barren_fallback_fill": build["barren_fallback_fill"],
            "fcanopy_values_floored": build["fcanopy_values_floored"],
            "acceptance": {
                "1_dyncv_compat_violations_by_year":
                    audit["dyncv_compat_violations_by_year"],
                "2_regression": {
                    "non_sanctioned_variables_identical":
                        all(audit["non_sanctioned_variables_identical"].values()),
                    "variables_compared":
                        len(audit["non_sanctioned_variables_identical"]),
                    "cv_change_on_existing_tiles_max":
                        audit["cv_change_on_existing_tiles_max"],
                    "cv_change_outside_gained_cells_max":
                        audit["cv_change_outside_gained_cells_max"],
                    "sanctioned_field_scope_violations":
                        audit["sanctioned_field_scope_violations"],
                    "fcanopy_floor_delta_max": audit["fcanopy_floor_delta_max"],
                    "nveg_changed_cells": audit["nveg_changed_cells"],
                    "nveg_changed_outside_gained_cells":
                        audit["nveg_changed_outside_gained_cells"],
                    "tiles_removed": audit["tiles_removed"],
                },
                "3_vic_contract": {
                    "nveg_bound_violations": audit["nveg_bound_violations"],
                    "nveg_rule_violations": audit["nveg_rule_violations"],
                    "cv_closure_bad_cells_1e-6": audit["cv_closure_bad_cells_1e-6"],
                    "root_fract_closure_bad_tiles_1e-5":
                        audit["root_fract_closure_bad_tiles_1e-5"],
                },
                "4_non_finite_on_tiles": audit["non_finite_on_tiles"],
                "5_fcanopy_min_finite": audit["fcanopy_min_finite"],
                "6_vic_preflight": {
                    "status": preflight["status"],
                    "problems": preflight["problems"],
                    "notes": preflight.get("notes", []),
                },
            },
            "audit_status": audit["status"],
        }
    manifest["inputs"]["union source (dynamic Cv)"] = load(
        getattr(args, "root_b_build"))["dynamic_cv"]
    manifest["inputs"]["domain"] = load(getattr(args, "root_b_build"))["domain"]
    manifest["active_cells"] = load(getattr(args, "root_b_audit"))["active_cells"]

    if any(s not in ("PASS",) for s in statuses):
        raise SystemExit(f"refusing to write manifest: statuses {statuses}")
    manifest["status"] = "passed_bundle_release_qa_pending_VIC_smoke"
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with open(output, "w") as handle:
        json.dump(manifest, handle, indent=2, sort_keys=True)
    print(f"wrote {output}")


if __name__ == "__main__":
    main()
