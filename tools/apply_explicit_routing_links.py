#!/usr/bin/env python3
"""Apply reviewed explicit links to a new topology-only diagnostic candidate."""

from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
from pathlib import Path

import netCDF4
import numpy as np

from vic_parameter.basin_topology import directed_cycles


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--links", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists() or args.report.exists():
        raise FileExistsError("refusing to overwrite explicit-link candidate or report")
    partial = args.output.with_suffix(args.output.suffix + ".partial")
    if partial.exists():
        raise FileExistsError(f"stale partial exists: {partial}")
    with args.links.open(newline="", encoding="utf-8") as stream:
        records = list(csv.DictReader(stream))
    with netCDF4.Dataset(args.input) as source:
        ids = np.ma.filled(source["downstream_id"][:], -1).astype(np.int32)
        downstream = np.ma.filled(source["downstream"][:], -1).astype(np.int32)
    original_downstream = downstream.copy()
    active = ids > 0
    active_ids = ids[active]
    id_to_flat = {int(value): index for index, value in enumerate(ids.ravel()) if value > 0}
    changes = []
    for record in records:
        source_id, target_id = int(record["source_id"]), int(record["target_id"])
        if source_id not in id_to_flat or target_id not in id_to_flat:
            raise ValueError(f"explicit link contains inactive ID: {source_id}->{target_id}")
        source_flat = id_to_flat[source_id]
        row, col = np.unravel_index(source_flat, ids.shape)
        previous = int(downstream[row, col])
        downstream[row, col] = target_id
        changes.append({"source_id": source_id, "previous_target_id": previous, "target_id": target_id})
    cycles = directed_cycles(active_ids, downstream[active])
    if cycles:
        raise ValueError(f"explicit links create {len(cycles)} non-self cycles")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(args.input, partial)
    try:
        with netCDF4.Dataset(partial, "r+") as output:
            output["downstream"][:] = downstream
            output.explicit_link_evidence = str(args.links.resolve())
            output.explicit_link_count = len(records)
            output.explicit_link_scope = "diagnostic sensitivity candidate; not approved production topology"
    except Exception:
        partial.unlink(missing_ok=True)
        raise
    os.replace(partial, args.output)
    report = {
        "input": str(args.input), "output": str(args.output),
        "evidence": str(args.links), "changes": changes,
        "active_cells": int(active.sum()),
        "self_links_before": int(np.count_nonzero(active & (original_downstream == ids))),
        "self_links_after": int(np.count_nonzero(active & (downstream == ids))),
        "nonself_cycles_after": 0,
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"created {args.output} with {len(records)} reviewed links")


if __name__ == "__main__":
    main()
