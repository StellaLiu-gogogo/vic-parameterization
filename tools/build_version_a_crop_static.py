#!/usr/bin/env python3
"""Build and audit the locked Version-A A3 crop static component."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from vic_parameter.human_impact.crop_static import audit_crop_static_component, write_crop_static_component


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(8 * 1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--a2", type=Path, required=True)
    parser.add_argument("--contract", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args()
    if args.manifest.exists():
        raise FileExistsError(f"refusing to overwrite {args.manifest}")
    write_crop_static_component(args.a2, args.output, args.contract)
    report = audit_crop_static_component(args.output, args.contract)
    report["output"] = {"path": str(args.output.resolve()), "sha256": sha256(args.output)}
    report["contract"] = {"path": str(args.contract.resolve()), "sha256": sha256(args.contract)}
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    args.manifest.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if report["status"] != "pass":
        raise RuntimeError(f"A3 crop static QA failed: {report['failures']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
