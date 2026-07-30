#!/usr/bin/env python3
"""Download pinned HydroBASINS/HydroLAKES archives safely and resumably."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import yaml


def sha1(path: Path) -> str:
    digest = hashlib.sha1()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def entries(config: dict) -> list[dict]:
    result = [dict(item, dataset="HydroBASINS") for item in config["hydrobasins"]["regions"]]
    result.append(
        {
            "dataset": "HydroLAKES",
            "code": "lakes",
            "name": config["hydrolakes"]["dataset"],
            "url": config["hydrolakes"]["url"],
            "content_length_bytes": config["hydrolakes"].get("content_length_bytes"),
            "sha1": config["hydrolakes"].get("sha1"),
        }
    )
    return result


def validate_existing(path: Path, item: dict) -> dict:
    size = path.stat().st_size
    expected_size = item.get("content_length_bytes")
    if expected_size is not None and size != expected_size:
        raise ValueError(f"{path}: size {size} != expected {expected_size}")
    checksum = sha1(path)
    expected_sha1 = item.get("sha1")
    if expected_sha1 is not None and checksum != expected_sha1:
        raise ValueError(f"{path}: SHA1 mismatch")
    return {"size_bytes": size, "sha1": checksum}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    if args.report.exists():
        raise FileExistsError(f"refusing to overwrite report {args.report}")
    config = yaml.safe_load(args.config.read_text())
    args.output_dir.mkdir(parents=True, exist_ok=True)
    records = []
    for item in entries(config):
        filename = Path(urlparse(item["url"]).path).name
        destination = args.output_dir / filename
        partial = destination.with_suffix(destination.suffix + ".partial")
        if not destination.exists():
            subprocess.run(
                [
                    "curl",
                    "--fail",
                    "--location",
                    "--retry",
                    "12",
                    "--retry-all-errors",
                    "--connect-timeout",
                    "60",
                    "--continue-at",
                    "-",
                    "--output",
                    str(partial),
                    item["url"],
                ],
                check=True,
            )
            validation = validate_existing(partial, item)
            os.replace(partial, destination)
        else:
            if partial.exists():
                raise FileExistsError(
                    f"both final and partial archive exist for {filename}"
                )
            validation = validate_existing(destination, item)
        records.append(
            {
                "dataset": item["dataset"],
                "region": item["code"],
                "url": item["url"],
                "path": str(destination.resolve()),
                **validation,
            }
        )
    report = {
        "schema_version": 1,
        "completed_utc": datetime.now(timezone.utc).isoformat(),
        "config": str(args.config.resolve()),
        "archives": records,
        "total_bytes": sum(record["size_bytes"] for record in records),
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.report.with_suffix(args.report.suffix + ".partial")
    temporary.write_text(json.dumps(report, indent=2) + "\n")
    os.replace(temporary, args.report)
    print(json.dumps({"archives": len(records), "total_bytes": report["total_bytes"]}))


if __name__ == "__main__":
    main()
