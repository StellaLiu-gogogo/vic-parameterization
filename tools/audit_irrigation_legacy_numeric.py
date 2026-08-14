#!/usr/bin/env python3
"""Audit legacy irrigation parameters against surviving sources and target grid."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


DEFAULT_IRRIGATION = Path(
    "/lustre/backup/WUR/ESG/marin052/irrigationParameters/output/irrigationParameters.nc"
)
DEFAULT_GROUNDWATER = Path(
    "/lustre/backup/WUR/ESG/marin052/waterUseForcing/irrigation/output/gwfrac/"
    "irrigationGroundwaterFraction_5min_global_2015.nc"
)
DEFAULT_LEGACY_MASK = Path(
    "/lustre/backup/WUR/ESG/marin052/irrigationParameters/input/landmask.nc"
)
DEFAULT_TARGET = Path(
    "/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/"
    "vic_global_5min_params_nogl.nc"
)


def run(command: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, check=True, capture_output=True, text=True)


def coordinates(path: Path) -> dict[str, list[float]]:
    payload = json.loads(run(["ncks", "--json", "-v", "lat,lon", str(path)]).stdout)
    variables = payload["variables"]
    return {name: variables[name]["data"] for name in ("lat", "lon")}


def compare_coordinates(left: Path, right: Path) -> dict[str, Any]:
    left_coords = coordinates(left)
    right_coords = coordinates(right)
    result: dict[str, Any] = {}
    for name in ("lat", "lon"):
        a = left_coords[name]
        b = right_coords[name]
        same_length = len(a) == len(b)
        max_abs_difference = max((abs(x - y) for x, y in zip(a, b)), default=0.0)
        result[name] = {
            "left_count": len(a),
            "right_count": len(b),
            "same_length": same_length,
            "max_abs_difference": max_abs_difference,
            "exactly_equal": same_length and a == b,
            "left_first_last": [a[0], a[-1]],
            "right_first_last": [b[0], b[-1]],
        }
    result["all_exactly_equal"] = all(result[name]["exactly_equal"] for name in ("lat", "lon"))
    return result


def cdo_diff(left: Path, left_var: str, right: Path, right_var: str) -> dict[str, Any]:
    command = [
        "cdo",
        "-s",
        "diffn",
        f"-selname,{left_var}",
        str(left),
        f"-selname,{right_var}",
        str(right),
    ]
    completed = run(command)
    report = completed.stdout.strip()
    return {
        "command": command,
        "no_reported_numeric_differences": not report,
        "difference_report": report,
        "warnings": completed.stderr.strip().splitlines(),
    }


def nan_count(
    path: Path, variable: str, temporary_dir: Path, active_mask: Path | None = None
) -> dict[str, int | None]:
    mask = temporary_dir / f"{variable}_nan_mask.nc"
    total = temporary_dir / f"{variable}_nan_total.nc"
    run(["ncap2", "-O", "-v", "-s", f"nan_mask=({variable} != {variable})", str(path), str(mask)])
    run(["ncwa", "-O", "-y", "ttl", "-v", "nan_mask", str(mask), str(total)])
    output = run(["ncks", "-H", "-C", "-v", "nan_mask", str(total)]).stdout
    match = re.search(r"nan_mask\s*=\s*([0-9]+)", output)
    if not match:
        raise RuntimeError(f"could not parse NaN count from {total}")
    total_count = int(match.group(1))
    active_count = None
    if active_mask is not None:
        active_output = run(
            ["cdo", "-s", "output", "-fldsum", "-ifthen", str(active_mask), str(mask)]
        ).stdout
        active_values = re.findall(r"[-+]?\d+(?:\.\d+)?", active_output)
        if not active_values:
            raise RuntimeError(f"could not parse active-grid NaN count for {variable}")
        active_count = int(float(active_values[-1]))
    return {"total": total_count, "active_grid": active_count}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--irrigation", type=Path, default=DEFAULT_IRRIGATION)
    parser.add_argument("--groundwater", type=Path, default=DEFAULT_GROUNDWATER)
    parser.add_argument("--legacy-mask", type=Path, default=DEFAULT_LEGACY_MASK)
    parser.add_argument("--target-parameters", type=Path, default=DEFAULT_TARGET)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    inputs = [args.irrigation, args.groundwater, args.legacy_mask, args.target_parameters]
    missing = [str(path) for path in inputs if not path.exists()]
    if missing:
        raise FileNotFoundError(f"missing audit inputs: {missing}")

    with tempfile.TemporaryDirectory(prefix="vic_irrigation_audit_") as tmp:
        temporary_dir = Path(tmp)
        result = {
            "schema_version": 1,
            "generated_utc": datetime.now(timezone.utc).isoformat(),
            "inputs": {
                "legacy_irrigation_parameter": str(args.irrigation),
                "surviving_groundwater_candidate_2015": str(args.groundwater),
                "legacy_landmask": str(args.legacy_mask),
                "target_parameters": str(args.target_parameters),
            },
            "coordinate_comparison": compare_coordinates(args.irrigation, args.target_parameters),
            "groundwater_coordinate_comparison": compare_coordinates(args.irrigation, args.groundwater),
            "mask_comparison": cdo_diff(args.legacy_mask, "mask", args.target_parameters, "run_cell"),
            "groundwater_value_comparison": cdo_diff(
                args.irrigation, "groundwater_fraction", args.groundwater, "groundwater_fraction"
            ),
            "nan_counts": {
                "legacy_groundwater_fraction": nan_count(
                    args.irrigation, "groundwater_fraction", temporary_dir, args.legacy_mask
                ),
                "surviving_groundwater_fraction": nan_count(
                    args.groundwater, "groundwater_fraction", temporary_dir
                ),
                "legacy_irrigation_efficiency": nan_count(
                    args.irrigation, "irrigation_efficiency", temporary_dir, args.legacy_mask
                ),
            },
        }

    result["conclusions"] = {
        "target_grid_exact_match": result["coordinate_comparison"]["all_exactly_equal"],
        "groundwater_grid_exact_match": result["groundwater_coordinate_comparison"]["all_exactly_equal"],
        "legacy_mask_matches_target_run_cell": result["mask_comparison"][
            "no_reported_numeric_differences"
        ],
        "groundwater_has_no_reported_numeric_differences": result["groundwater_value_comparison"][
            "no_reported_numeric_differences"
        ],
        "legacy_efficiency_contains_nan": result["nan_counts"]["legacy_irrigation_efficiency"][
            "total"
        ]
        > 0,
        "legacy_efficiency_contains_active_grid_nan": result["nan_counts"][
            "legacy_irrigation_efficiency"
        ]["active_grid"]
        > 0,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {args.output}")


if __name__ == "__main__":
    main()
