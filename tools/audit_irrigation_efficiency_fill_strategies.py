#!/usr/bin/env python3
"""Compare diagnostic irrigation-efficiency gap-filling strategies."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path


def run(command: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, check=True, capture_output=True, text=True)


def scalar(command: list[str]) -> float:
    output = run(command).stdout
    values = re.findall(r"[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?", output)
    if not values:
        raise RuntimeError(f"could not parse scalar output from {command}")
    return float(values[-1])


def masked_stats(field: Path, mask: Path) -> dict[str, float]:
    base = ["-ifthen", str(mask), str(field)]
    cell_count = scalar(["cdo", "-s", "output", "-fldsum", str(mask)])
    field_sum = scalar(["cdo", "-s", "output", "-fldsum", *base])
    return {
        "minimum": scalar(["cdo", "-s", "output", "-fldmin", *base]),
        "arithmetic_mean": field_sum / cell_count,
        "gridcell_area_weighted_mean": scalar(["cdo", "-s", "output", "-fldmean", *base]),
        "maximum": scalar(["cdo", "-s", "output", "-fldmax", *base]),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--legacy-irrigation", type=Path, required=True)
    parser.add_argument("--source-30min", type=Path, required=True)
    parser.add_argument("--target-grid", type=Path, required=True)
    parser.add_argument("--target-mask", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    with tempfile.TemporaryDirectory(prefix="vic_irrigation_fill_audit_") as tmp_name:
        tmp = Path(tmp_name)
        normalized = tmp / "source_nan_as_missing.nc"
        raw_gap_mask = tmp / "raw_gap_mask.nc"
        gap_mask = tmp / "active_gap_mask.nc"
        run(
            [
                "ncap2", "-O", "-v", "-s",
                "gap_mask=(irrigation_efficiency != irrigation_efficiency)",
                str(args.legacy_irrigation), str(raw_gap_mask),
            ]
        )
        run(["cdo", "-s", "-O", "ifthen", str(args.target_mask), str(raw_gap_mask), str(gap_mask)])
        run(
            [
                "cdo", "-s", "-O", "setmissval,nan", "-selname,irrigation_efficiency",
                str(args.source_30min), str(normalized),
            ]
        )

        strategies: dict[str, dict[str, object]] = {}
        outputs: dict[str, Path] = {}
        for name, operator in (("nearest_valid", "setmisstonn"), ("distance_weighted_4", "setmisstodis,4")):
            filled_30min = tmp / f"{name}_30min.nc"
            filled_5min = tmp / f"{name}_5min.nc"
            run(["cdo", "-s", "-O", operator, str(normalized), str(filled_30min)])
            run(
                [
                    "cdo", "-s", "-O", "sellonlatbox,-180,180,-56,84",
                    f"-remapnn,{args.target_grid}", str(filled_30min), str(filled_5min),
                ]
            )
            outputs[name] = filled_5min
            strategies[name] = {"cdo_operator": operator, "gap_cell_statistics": masked_stats(filled_5min, gap_mask)}

        difference = tmp / "nearest_minus_distance.nc"
        run(
            [
                "cdo", "-s", "-O", "sub", str(outputs["nearest_valid"]),
                str(outputs["distance_weighted_4"]), str(difference),
            ]
        )
        result = {
            "schema_version": 1,
            "generated_utc": datetime.now(timezone.utc).isoformat(),
            "status": "diagnostic_only_not_approved_for_production",
            "inputs": {
                "source_30min": str(args.source_30min),
                "legacy_irrigation": str(args.legacy_irrigation),
                "target_grid": str(args.target_grid),
                "target_mask": str(args.target_mask),
            },
            "strategies": strategies,
            "nearest_minus_distance_gap_statistics": masked_stats(difference, gap_mask),
            "interpretation": [
                "Both strategies fill source cells without changing already finite source values.",
                "Nearest-neighbor target remapping preserves the regional piecewise-constant interpretation.",
                "A scientific choice between fill strategies remains required before production.",
            ],
        }

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {args.output}")


if __name__ == "__main__":
    main()
