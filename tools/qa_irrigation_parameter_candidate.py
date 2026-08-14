#!/usr/bin/env python3
"""Run interface and numerical QA for an irrigation-parameter candidate."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


DEFAULT_GROUNDWATER = Path(
    "/lustre/backup/WUR/ESG/marin052/waterUseForcing/irrigation/output/gwfrac/"
    "irrigationGroundwaterFraction_5min_global_2015.nc"
)
DEFAULT_LEGACY = Path(
    "/lustre/backup/WUR/ESG/marin052/irrigationParameters/output/irrigationParameters.nc"
)


def run(command: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, check=True, capture_output=True, text=True)


def ncks_json(path: Path, *args: str) -> dict[str, Any]:
    return json.loads(run(["ncks", "--json", *args, str(path)]).stdout)


def coordinates(path: Path) -> dict[str, list[float]]:
    variables = ncks_json(path, "-v", "lat,lon")["variables"]
    return {name: variables[name]["data"] for name in ("lat", "lon")}


def nan_count(path: Path, variable: str, tmp: Path) -> int:
    mask = tmp / f"{variable}_nan.nc"
    total = tmp / f"{variable}_nan_total.nc"
    run(["ncap2", "-O", "-v", "-s", f"nan_mask=({variable} != {variable})", str(path), str(mask)])
    run(["ncwa", "-O", "-y", "ttl", "-v", "nan_mask", str(mask), str(total)])
    text = run(["ncks", "-H", "-C", "-v", "nan_mask", str(total)]).stdout
    match = re.search(r"nan_mask\s*=\s*([0-9]+)", text)
    if not match:
        raise RuntimeError(f"unable to parse NaN count for {variable}")
    return int(match.group(1))


def cdo_stats(path: Path, variable: str) -> dict[str, float | int]:
    text = run(["cdo", "-s", "infon", f"-selname,{variable}", str(path)]).stdout
    line = [item for item in text.splitlines() if f": {variable}" in item][-1]
    left, _ = line.rsplit(":", 1)
    fields = left.split()
    return {
        "grid_size": int(fields[-6]),
        "missing_count": int(fields[-5]),
        "minimum": float(fields[-3]),
        "mean": float(fields[-2]),
        "maximum": float(fields[-1]),
    }


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def no_cdo_differences(left: Path, variable: str, right: Path, right_operator: str) -> bool:
    completed = run(
        [
            "cdo", "-s", "diffn", f"-selname,{variable}", str(left),
            right_operator, f"-selname,{variable}", str(right),
        ]
    )
    return not completed.stdout.strip()


def efficiency_overlap_unchanged(candidate: Path, legacy: Path, tmp: Path) -> bool:
    normalized = tmp / "legacy_efficiency_nan_as_missing.nc"
    candidate_overlap = tmp / "candidate_efficiency_legacy_overlap.nc"
    normalized_common = tmp / "legacy_efficiency_common_missing.nc"
    candidate_common = tmp / "candidate_efficiency_common_missing.nc"
    run(
        [
            "cdo", "-s", "-O", "setmissval,nan", "-selname,irrigation_efficiency",
            str(legacy), str(normalized),
        ]
    )
    run(
        [
            "cdo", "-s", "-O", "ifthen", str(normalized),
            "-selname,irrigation_efficiency", str(candidate), str(candidate_overlap),
        ]
    )
    run(["cdo", "-s", "-O", "setmisstoc,0", str(normalized), str(normalized_common)])
    run(["cdo", "-s", "-O", "setmisstoc,0", str(candidate_overlap), str(candidate_common)])
    return no_cdo_differences(candidate_common, "irrigation_efficiency", normalized_common, "-copy")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--target-parameters", type=Path, required=True)
    parser.add_argument("--groundwater-source", type=Path, default=DEFAULT_GROUNDWATER)
    parser.add_argument("--legacy-irrigation", type=Path, default=DEFAULT_LEGACY)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    metadata = ncks_json(args.candidate, "-m")
    global_metadata = ncks_json(args.candidate, "-M")
    class_data = ncks_json(args.candidate, "-v", "irr_class,veg_class,paddy")["variables"]
    candidate_coords = coordinates(args.candidate)
    target_coords = coordinates(args.target_parameters)
    variables = metadata["variables"]
    dimensions = metadata["dimensions"]
    malformed = [name for name, item in variables.items() if "eulaVlliF_" in item.get("attributes", {})]

    with tempfile.TemporaryDirectory(prefix="vic_irrigation_candidate_qa_") as tmp_name:
        tmp = Path(tmp_name)
        groundwater_stats = cdo_stats(args.candidate, "groundwater_fraction")
        efficiency_stats = cdo_stats(args.candidate, "irrigation_efficiency")
        nan_counts = {
            name: nan_count(args.candidate, name, tmp)
            for name in ("groundwater_fraction", "irrigation_efficiency")
        }
        efficiency_overlap_matches = efficiency_overlap_unchanged(
            args.candidate, args.legacy_irrigation, tmp
        )

    inactive_count = 5_069_049
    checks = {
        "dimensions_exact": dimensions == {"lat": 1680, "lon": 4320, "irr_class": 2},
        "spatial_variable_dimensions_exact": all(
            variables[name]["shape"] == ["lat", "lon"]
            for name in ("groundwater_fraction", "irrigation_efficiency")
        ),
        "veg_class_exact": class_data["veg_class"]["data"] == [14, 15],
        "paddy_exact": class_data["paddy"]["data"] == [0, 1],
        "coordinates_exact": candidate_coords == target_coords,
        "no_malformed_fillvalue_attributes": not malformed,
        "no_nan": all(value == 0 for value in nan_counts.values()),
        "missing_counts_match_inactive_domain": all(
            stats["missing_count"] == inactive_count
            for stats in (groundwater_stats, efficiency_stats)
        ),
        "groundwater_range_valid": 0 <= groundwater_stats["minimum"] <= groundwater_stats["maximum"] <= 1,
        "efficiency_range_valid": 1 <= efficiency_stats["minimum"] <= efficiency_stats["maximum"] <= 10,
        "candidate_status_present": global_metadata.get("attributes", {}).get("product_status") == "candidate_not_promoted",
        "groundwater_matches_2015_source": no_cdo_differences(
            args.candidate, "groundwater_fraction", args.groundwater_source, "-seltimestep,1"
        ),
        "efficiency_matches_legacy_where_legacy_is_finite": efficiency_overlap_matches,
    }
    result = {
        "schema_version": 1,
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "candidate": str(args.candidate),
        "size_bytes": args.candidate.stat().st_size,
        "sha256": sha256(args.candidate),
        "checks": checks,
        "all_checks_pass": all(checks.values()),
        "statistics": {
            "groundwater_fraction": groundwater_stats,
            "irrigation_efficiency": efficiency_stats,
            "nan_counts": nan_counts,
            "malformed_fillvalue_variables": malformed,
        },
        "promotion_status": "candidate_not_promoted",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {args.output}; all_checks_pass={result['all_checks_pass']}")
    if not result["all_checks_pass"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
