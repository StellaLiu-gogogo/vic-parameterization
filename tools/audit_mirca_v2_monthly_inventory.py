#!/usr/bin/env python3
"""Audit the extracted MIRCA-OS v2 monthly-growing-area inventory."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path


NAME = re.compile(r"^MIRCA-OS_(?P<crop>.+)_(?P<year>\d{4})_(?P<system>ir|rf)\.nc$")
YEARS = (2000, 2005, 2010, 2015, 2020)


def metadata(path: Path) -> dict:
    completed = subprocess.run(
        ["ncks", "--json", "-m", str(path)], check=True, text=True, capture_output=True
    )
    return json.loads(completed.stdout)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"refusing to overwrite {args.output}")
    records = []
    for year in YEARS:
        paths = sorted((args.root / str(year)).glob("*.nc"))
        parsed = []
        for path in paths:
            match = NAME.match(path.name)
            if match is None or int(match.group("year")) != year:
                raise ValueError(f"invalid monthly filename: {path}")
            parsed.append(match.groupdict())
        counts = {
            system: sum(item["system"] == system for item in parsed)
            for system in ("ir", "rf")
        }
        rice = {
            system: sum(
                item["system"] == system and item["crop"].startswith("Rice")
                for item in parsed
            )
            for system in ("ir", "rf")
        }
        if counts != {"ir": 29, "rf": 28} or rice != {"ir": 3, "rf": 3}:
            raise ValueError(f"incomplete year {year}: counts={counts}, rice={rice}")
        samples = {}
        for system in ("ir", "rf"):
            sample = next(path for path in paths if path.name.endswith(f"_{system}.nc"))
            info = metadata(sample)
            dimensions = info.get("dimensions", {})
            variable = info.get("variables", {}).get("harvested_area", {})
            if dimensions != {"month": 12, "latitude": 2160, "longitude": 4320}:
                raise ValueError(f"unexpected dimensions in {sample}: {dimensions}")
            if variable.get("shape") != ["month", "latitude", "longitude"]:
                raise ValueError(f"unexpected harvested_area dimensions in {sample}")
            samples[system] = {
                "path": str(sample.resolve()),
                "dimensions": dimensions,
                "data_variable": "harvested_area",
                "long_name": variable.get("attributes", {}).get("long_name"),
            }
        records.append({"year": year, "file_count": len(paths), "counts": counts, "rice": rice, "samples": samples})
    payload = {
        "schema_version": 1,
        "status": "pass",
        "scientific_semantics": "official MIRCA-OS v2 monthly growing area grids; NetCDF data variable is named harvested_area",
        "archive": str(args.archive.resolve()),
        "root": str(args.root.resolve()),
        "total_files": sum(item["file_count"] for item in records),
        "years": records,
        "option2_input_inventory_gate": "pass",
        "remaining_gate": "numeric monthly aggregation and area-bound QA",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
