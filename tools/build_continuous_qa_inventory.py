#!/usr/bin/env python3
"""Freeze one multi-product inventory for configured continuous-MODIS QA samples."""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

from vic_parameter.modis.inventory import query_inventory


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"Refusing to overwrite inventory: {args.output}")
    config = yaml.safe_load(args.config.read_text())
    jobs = []
    for sample in config["samples"]:
        if sample.get("status") == "complete":
            continue
        for product in ("MCD15A2H", "MCD43A3", "MOD13A1"):
            nominal = datetime.fromisoformat(str(sample[product])).replace(tzinfo=timezone.utc)
            start = nominal.isoformat().replace("+00:00", "Z")
            end = (nominal + timedelta(hours=23, minutes=59, seconds=59)).isoformat().replace("+00:00", "Z")
            jobs.append((sample["id"], sample["tile"], product, nominal, start, end))

    def query(job):
        sample_id, tile, product, nominal, start, end = job
        granules = query_inventory(product, start, end, tiles={tile})
        exact = [
            granule for granule in granules
            if granule.year == nominal.year
            and granule.doy == int(nominal.strftime("%j"))
        ]
        if len(exact) != 1:
            raise ValueError(
                f"Expected one {sample_id} {product} {tile} {nominal.date()}, "
                f"found {len(exact)}"
            )
        return job, exact[0]

    selected = {}
    requests = []
    with ThreadPoolExecutor(max_workers=4) as executor:
        results = list(executor.map(query, jobs))
    for job, granule in results:
        sample_id, tile, product, nominal, _start, _end = job
        key = granule.producer_granule_id
        selected[key] = granule
        requests.append({
            "sample": sample_id, "product": product,
            "tile": tile, "nominal_date": str(nominal.date()),
            "producer_granule_id": key,
        })
    granules = sorted(selected.values(), key=lambda g: (g.product, g.year, g.doy, g.tile))
    document = {
        "schema_version": 1,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "source_config": str(args.config.resolve()),
        "count": len(granules),
        "expected_bytes": sum(g.size_bytes or 0 for g in granules),
        "requests": requests,
        "granules": [asdict(g) for g in granules],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_suffix(args.output.suffix + ".partial")
    temporary.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n")
    temporary.replace(args.output)
    print(json.dumps({"inventory": str(args.output.resolve()), "count": len(granules)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
