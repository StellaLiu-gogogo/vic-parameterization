#!/usr/bin/env python3
"""Create the file-level QA inventory for Version A Option 2."""

import argparse
import json
from pathlib import Path


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def entries(paths: list[Path]) -> list[dict]:
    return [{"path": str(path.resolve()), "bytes": path.stat().st_size} for path in paths]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("outputs/human_impact/version_a/option2"))
    parser.add_argument("--manifest-root", type=Path, default=Path("manifests/human_impact/monthly_landuse_option2_v1"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"refusing to overwrite {args.output}")

    cv = sorted((args.root / "monthly_landuse/v1").glob("coverage_VersionA_Option2_*.nc"))
    veg = sorted((args.root / "monthly_veghist/v1").glob("*monthly_veghist_*.nc"))
    bundle = sorted((args.root / "v1").glob("*.nc"))
    cv_qa = sorted(args.manifest_root.glob("coverage_VersionA_Option2_????_v1_QA.json"))
    veg_qa = sorted(args.manifest_root.glob("B7_Option2_monthly_veghist_????_v1_QA.json"))
    cv_reports = [load(path) for path in cv_qa]
    veg_reports = [load(path) for path in veg_qa]
    years = list(range(2003, 2023))
    complete = len(cv) == len(veg) == len(cv_qa) == len(veg_qa) == 20
    complete &= [int(path.stem[-4:]) for path in cv] == years
    complete &= [int(path.stem[-4:]) for path in veg] == years
    all_pass = all(item.get("status") == "pass" for item in [*cv_reports, *veg_reports])
    all_pass &= load(args.manifest_root / "HumanImpact_VersionA_Option2_complete_bundle_v1_QA.json")["status"] == "pass"
    payload = {
        "schema_version": 1,
        "status": "pass" if complete and all_pass and len(bundle) == 1 else "fail",
        "product_status": "file-level QA complete; pending regional multiyear VIC conservation test",
        "years": years,
        "counts": {"bundle": len(bundle), "monthly_cv": len(cv), "monthly_veghist": len(veg)},
        "bytes": {
            "bundle": sum(item["bytes"] for item in entries(bundle)),
            "monthly_cv": sum(item["bytes"] for item in entries(cv)),
            "monthly_veghist": sum(item["bytes"] for item in entries(veg)),
        },
        "cross_year_maximums": {
            key: max(report["metrics"][key] for report in cv_reports)
            for key in cv_reports[0]["metrics"]
        },
        "veghist_active_missing_total": sum(
            report["statistics"][name]["active_missing"]
            for report in veg_reports for name in ("lai", "fcanopy", "albedo")
        ),
        "files": {"bundle": entries(bundle), "monthly_cv": entries(cv), "monthly_veghist": entries(veg)},
        "qa_reports": {"monthly_cv": entries(cv_qa), "monthly_veghist": entries(veg_qa)},
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2) + "\n")
    print(json.dumps({key: payload[key] for key in ("status", "product_status", "counts", "bytes", "cross_year_maximums", "veghist_active_missing_total")}, indent=2))
    if payload["status"] != "pass":
        raise RuntimeError("Option 2 inventory failed")


if __name__ == "__main__":
    main()
