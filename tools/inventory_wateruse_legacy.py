#!/usr/bin/env python3
"""Machine-readable inventory of the legacy water-use products.

Walks the configured roots, opens every NetCDF header (never the payload), and
records grid, variables, units, fill values, compression, chunking, calendar and
the decoded time axis. Emits newline-delimited JSON so the scan can be resumed
and joined later.

Checksums: a full SHA256 is only computed for files below ``--checksum-max-mb``.
Larger files get a cheap content fingerprint (size plus the first and last 1 MB)
which is enough to detect byte-identical copies across directories.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import traceback
from pathlib import Path

import netCDF4
import numpy as np


def fingerprint(path: Path, full_below_mb: float) -> dict:
    size = path.stat().st_size
    if size <= full_below_mb * 1e6:
        h = hashlib.sha256()
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
        return {"sha256": h.hexdigest(), "fingerprint_kind": "full"}
    h = hashlib.sha256(str(size).encode())
    with open(path, "rb") as fh:
        h.update(fh.read(1 << 20))
        fh.seek(max(0, size - (1 << 20)))
        h.update(fh.read(1 << 20))
    return {"sha256": h.hexdigest(), "fingerprint_kind": "head_tail_1MB"}


def describe_time(ds: netCDF4.Dataset) -> dict:
    for name in ("time", "TIME", "t"):
        if name in ds.variables:
            var = ds.variables[name]
            values = np.asarray(var[:]).astype(float).tolist()
            info = {
                "time_name": name,
                "n_steps": len(values),
                "units": getattr(var, "units", None),
                "calendar": getattr(var, "calendar", None),
                "first": values[0] if values else None,
                "last": values[-1] if values else None,
            }
            try:
                dates = netCDF4.num2date(
                    np.asarray(var[:]), getattr(var, "units", ""),
                    getattr(var, "calendar", "standard"),
                    only_use_cftime_datetimes=True,
                )
                info["first_date"] = str(np.asarray(dates).ravel()[0])
                info["last_date"] = str(np.asarray(dates).ravel()[-1])
            except Exception as exc:
                info["decode_error"] = f"{type(exc).__name__}: {exc}"
            return info
    return {"time_name": None}


def describe(path: Path, root: Path, full_below_mb: float) -> dict:
    record = {
        "path": str(path),
        "root": str(root),
        "relpath": str(path.relative_to(root)),
        "size_bytes": path.stat().st_size,
        "mtime": path.stat().st_mtime,
    }
    record.update(fingerprint(path, full_below_mb))
    try:
        with netCDF4.Dataset(path) as ds:
            record["format"] = ds.data_model
            record["dimensions"] = {k: len(v) for k, v in ds.dimensions.items()}
            record["global_attributes"] = {
                k: str(getattr(ds, k))[:4000] for k in ds.ncattrs()
            }
            variables = {}
            for name, var in ds.variables.items():
                filters = var.filters() or {}
                entry = {
                    "dims": list(var.dimensions),
                    "dtype": str(var.dtype),
                    "units": getattr(var, "units", None),
                    "long_name": getattr(var, "long_name", None),
                    "_FillValue": float(var._FillValue) if hasattr(var, "_FillValue") else None,
                    "zlib": bool(filters.get("zlib", False)),
                    "complevel": filters.get("complevel"),
                    "chunking": var.chunking() if var.chunking() != "contiguous" else "contiguous",
                }
                if name in ("lat", "latitude", "lon", "longitude") and var.size:
                    values = np.asarray(var[:]).astype(float)
                    entry["first"], entry["last"], entry["n"] = (
                        float(values[0]), float(values[-1]), int(values.size)
                    )
                    entry["ascending"] = bool(values[-1] > values[0])
                variables[name] = entry
            record["variables"] = variables
            record["time"] = describe_time(ds)
    except Exception as exc:
        record["error"] = f"{type(exc).__name__}: {exc}"
        record["traceback"] = traceback.format_exc(limit=3)
    return record


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--roots", nargs="+", required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--checksum-max-mb", type=float, default=64.0)
    p.add_argument("--suffixes", nargs="+", default=[".nc", ".nc4"])
    args = p.parse_args()

    args.out.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if args.out.exists():  # resume
        for line in args.out.read_text().splitlines():
            try:
                done.add(json.loads(line)["path"])
            except Exception:
                pass
        print(f"resuming; {len(done)} records already present", flush=True)

    written = 0
    with open(args.out, "a") as sink:
        for root_str in args.roots:
            root = Path(root_str)
            for dirpath, _, filenames in os.walk(root):
                for filename in sorted(filenames):
                    if not any(filename.endswith(s) for s in args.suffixes):
                        continue
                    path = Path(dirpath) / filename
                    if str(path) in done:
                        continue
                    sink.write(json.dumps(describe(path, root, args.checksum_max_mb), default=str) + "\n")
                    written += 1
                    if written % 200 == 0:
                        sink.flush()
                        print(f"{written} files inventoried (latest: {path.name})", flush=True)
    print(f"done; {written} new records -> {args.out}", flush=True)


if __name__ == "__main__":
    main()
