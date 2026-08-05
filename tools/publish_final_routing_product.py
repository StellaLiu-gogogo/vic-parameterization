#!/usr/bin/env python3
"""Atomically publish an approved versioned VIC routing parameter product."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile

import netCDF4
import numpy as np


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--gate-report", type=Path, required=True)
    parser.add_argument("--topology-audit", type=Path, required=True)
    parser.add_argument("--grdc-report", type=Path, required=True)
    parser.add_argument("--science-report", type=Path, required=True)
    parser.add_argument("--decisions", type=Path, required=True)
    args = parser.parse_args()
    for path in (
        args.candidate, args.gate_report, args.topology_audit,
        args.grdc_report, args.science_report, args.decisions,
    ):
        if not path.is_file():
            raise FileNotFoundError(path)
    gate = json.loads(args.gate_report.read_text(encoding="utf-8"))
    if gate.get("all_gates_pass") is not True:
        raise ValueError("monthly production gate has not passed")
    final_directory = args.output_root / args.version
    if final_directory.exists():
        raise FileExistsError(f"refusing to overwrite version {final_directory}")
    args.output_root.mkdir(parents=True, exist_ok=True)
    created = datetime.now(timezone.utc).isoformat()
    filename = f"vic_global_5min_routing_{args.version}.nc"
    staging = Path(tempfile.mkdtemp(prefix=f".{args.version}.partial-", dir=args.output_root))
    try:
        product = staging / filename
        shutil.copy2(args.candidate, product)
        with netCDF4.Dataset(product, "r+") as dataset:
            dataset.product_version = args.version
            dataset.product_status = "approved versioned final routing parameter product"
            dataset.product_created_utc = created
            dataset.product_source_candidate = str(args.candidate.resolve())
            dataset.product_month_gate_report = str(args.gate_report.resolve())
            dataset.routing_method = "HydroSHEDS 30 arc-second native D8 mainstem upscaled to 5 arc-minute"
            dataset.sink_policy = "HydroBASINS/HydroLAKES center semantics, sink-only fallback, acyclic"
            dataset.lake_alexandrina_policy = "16-cell internal D8 tree to unique Murray mouth outlet"
            dataset.dateline_policy = "six reviewed periodic connections"
            dataset.slope_floor_m_per_m = 1.0e-5
        with netCDF4.Dataset(product) as dataset:
            ids = np.ma.filled(dataset["downstream_id"][:], -1)
            downstream = np.ma.filled(dataset["downstream"][:], -1)
            active = ids > 0
            product_summary = {
                "active_cells": int(active.sum()),
                "self_outlets": int(np.count_nonzero(active & (ids == downstream))),
                "dimensions": {name: len(value) for name, value in dataset.dimensions.items()},
                "variables": sorted(dataset.variables),
            }
        checksum = sha256(product)
        manifest = {
            "product_version": args.version,
            "created_utc": created,
            "product_file": filename,
            "bytes": product.stat().st_size,
            "sha256": checksum,
            "source_candidate": str(args.candidate.resolve()),
            "summary": product_summary,
            "locked_parameters": {
                "native_hydrosheds_resolution": "30 arc-second",
                "vic_resolution": "5 arc-minute",
                "slope_floor_m_per_m": 1.0e-5,
                "hydrolakes_rasterization": "center",
                "dateline_periodic_links": 6,
                "alexandrina_unique_outlet": True,
                "breach_baseline_reference": {
                    "dist": 100, "max_cost": 100, "flat_increment": 0.001,
                    "fill": True, "min_dist": False,
                },
            },
            "production_gates": gate,
            "evidence": {
                "topology_audit": str(args.topology_audit.resolve()),
                "grdc_report": str(args.grdc_report.resolve()),
                "science_report": str(args.science_report.resolve()),
                "decisions": str(args.decisions.resolve()),
            },
        }
        (staging / "manifest.json").write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        (staging / "SHA256SUMS").write_text(f"{checksum}  {filename}\n", encoding="ascii")
        os.replace(staging, final_directory)
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    print(json.dumps({
        "directory": str(final_directory), "product": str(final_directory / filename),
        "sha256": checksum,
    }, indent=2))


if __name__ == "__main__":
    main()
