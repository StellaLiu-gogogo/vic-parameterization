#!/usr/bin/env python3
"""Freeze Nauta MPR source identities without modifying the source project."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import yaml


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(16 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _entry(path: Path, hash_file: bool) -> dict[str, object]:
    stat = path.stat()
    result: dict[str, object] = {
        "path": str(path.resolve()),
        "size_bytes": stat.st_size,
        "mtime_ns": stat.st_mtime_ns,
    }
    if hash_file:
        result["sha256"] = _sha256(path)
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=Path("configs/soil/nauta_mpr_reproduced_v1.yaml"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--hash-large-inputs", action="store_true")
    args = parser.parse_args()
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    evidence = {
        "mpr_executable": Path(config["mpr"]["executable"]),
        "successful_stage1_log": Path(config["references"]["successful_stage1_log"]),
        "successful_stage2_log": Path(config["references"]["successful_stage2_log"]),
        "successful_infilt_log": Path(config["references"]["successful_infilt_log"]),
    }
    payload = {
        "schema_version": 1,
        "product_id": config["product_id"],
        "source_project": config["source_project"],
        "mpr_source_commit": config["mpr"]["source_commit"],
        "mpr_source_dirty": config["mpr"]["source_dirty"],
        "config": _entry(args.config, True),
        "inputs": {
            name: _entry(Path(path), args.hash_large_inputs)
            for name, path in config["inputs"].items()
        },
        "evidence": {name: _entry(path, True) for name, path in evidence.items()},
        "large_inputs_hashed": args.hash_large_inputs,
    }
    if args.output.exists():
        raise FileExistsError(f"Refusing to overwrite {args.output}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_suffix(args.output.suffix + ".partial")
    temporary.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(args.output)


if __name__ == "__main__":
    main()

