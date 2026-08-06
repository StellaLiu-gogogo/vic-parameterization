#!/usr/bin/env python3
"""Audit every raw MCD43A3 HDF in one frozen year/tile inventory."""

from __future__ import annotations

import argparse
import hashlib
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import rasterio

LAYERS = (
    "Albedo_WSA_shortwave",
    "BRDF_Albedo_Band_Mandatory_Quality_shortwave",
)


def sha256(path: Path, block_size: int = 8 * 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(block_size):
            digest.update(block)
    return digest.hexdigest()


def audit_layers(path: Path) -> dict[str, dict[str, object]]:
    with rasterio.open(path) as container:
        subdatasets = container.subdatasets
    result: dict[str, dict[str, object]] = {}
    for layer in LAYERS:
        matches = [name for name in subdatasets if name.rsplit(":", 1)[-1] == layer]
        if len(matches) != 1:
            raise ValueError(f"{path}: expected one {layer}, found {len(matches)}")
        with rasterio.open(matches[0]) as source:
            windows_read = 0
            for _, window in source.block_windows(1):
                source.read(1, window=window)
                windows_read += 1
            result[layer] = {
                "dtype": source.dtypes[0],
                "height": source.height,
                "all_blocks_read": True,
                "block_windows_read": windows_read,
                "width": source.width,
            }
    return result


def audit(inventory: Path, raw_root: Path) -> dict[str, object]:
    document = json.loads(inventory.read_text())
    failures: list[dict[str, object]] = []
    files: list[dict[str, object]] = []
    for item in document["granules"]:
        name = Path(urlparse(item["url"]).path).name
        path = raw_root / item["product"] / str(item["year"]) / item["tile"] / name
        try:
            actual_size = path.stat().st_size
            expected_size = int(item["size_bytes"])
            digest = sha256(path)
            layers = audit_layers(path)
            files.append({
                "path": str(path.resolve()),
                "inventory_size_bytes": expected_size,
                "size_bytes": actual_size,
                "size_delta_bytes": actual_size - expected_size,
                "sha256": digest,
                "layers": layers,
            })
        except Exception as error:  # Preserve every failed path for cleanup exclusion.
            failures.append({"path": str(path.resolve()), "error": repr(error)})
    return {
        "schema_version": 1,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "product": document["product"],
        "year": document["year"],
        "tile": document["tile"],
        "inventory": str(inventory.resolve()),
        "expected_count": document["count"],
        "audited_count": len(files),
        "audited_bytes": sum(item["size_bytes"] for item in files),
        "failures": failures,
        "files": files,
        "complete": len(files) == document["count"] and not failures,
    }


def write_atomic(payload: dict[str, object], output: Path) -> None:
    if output.exists():
        raise FileExistsError(f"Refusing to overwrite {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_name(f".{output.name}.{uuid.uuid4().hex}.tmp")
    temporary.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    temporary.replace(output)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--raw-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    payload = audit(args.inventory, args.raw_root)
    write_atomic(payload, args.output)
    print(json.dumps({key: payload[key] for key in (
        "year", "tile", "expected_count", "audited_count", "audited_bytes", "complete"
    )}, sort_keys=True))
    if not payload["complete"]:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
