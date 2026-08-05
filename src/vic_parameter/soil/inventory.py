"""Read-only source inventory helpers for soil provenance locking."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Iterable


def sha256_file(path: str | Path, *, block_size: int = 8 * 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        while block := stream.read(block_size):
            digest.update(block)
    return digest.hexdigest()


def inventory_paths(paths: Iterable[str | Path]) -> list[dict[str, object]]:
    records: list[dict[str, object]] = []
    for raw_path in paths:
        path = Path(raw_path).resolve()
        stat = path.stat()
        records.append(
            {
                "path": str(path),
                "size_bytes": stat.st_size,
                "mtime_ns": stat.st_mtime_ns,
                "sha256": sha256_file(path),
            }
        )
    return records
