"""Authenticated, resumable downloads driven by a frozen inventory."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


@dataclass(frozen=True)
class DownloadResult:
    name: str
    path: str
    size_bytes: int
    sha256: str
    completed_utc: str


def _sha256(path: Path, block_size: int = 8 * 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(block_size):
            digest.update(block)
    return digest.hexdigest()


def _validate_private_file(path: Path, label: str) -> None:
    if not path.is_file():
        raise FileNotFoundError(f"{label} file not found: {path}")
    if path.stat().st_mode & 0o077:
        raise PermissionError(f"{label} must not be accessible by group/others: {path}")


def _size_matches(actual: int, expected: int) -> bool:
    """Allow only CMR metadata rounding, not a meaningfully truncated file."""
    return abs(actual - expected) <= max(1024, expected * 0.01)


def download_granule(
    granule: dict[str, Any],
    destination_dir: str | Path,
    *,
    netrc: str | Path,
    cookie_jar: str | Path,
    minimum_free_bytes: int = 20 * 1024**3,
) -> DownloadResult:
    """Download one granule with curl and publish only after verification."""
    destination_dir = Path(destination_dir).resolve()
    destination_dir.mkdir(parents=True, exist_ok=True)
    netrc = Path(netrc).expanduser().resolve()
    cookie_jar = Path(cookie_jar).expanduser().resolve()
    _validate_private_file(netrc, ".netrc")
    if cookie_jar.exists():
        _validate_private_file(cookie_jar, "cookie jar")

    free = shutil.disk_usage(destination_dir).free
    expected = granule.get("size_bytes") or 0
    if free - expected < minimum_free_bytes:
        raise OSError(
            f"Insufficient free space: {free} bytes free, {expected} expected, "
            f"{minimum_free_bytes} reserve required"
        )

    url = granule["url"]
    name = Path(urlparse(url).path).name
    allowed_extensions = (".hdf", ".h5", ".nc", ".nc4")
    identity = name
    for extension in allowed_extensions:
        if identity.lower().endswith(extension):
            identity = identity[: -len(extension)]
            break
    if not name or identity != granule["producer_granule_id"]:
        raise ValueError(f"URL filename does not match inventory identity: {url}")
    final = destination_dir / name
    partial = destination_dir / f"{name}.partial"
    if final.exists():
        actual_size = final.stat().st_size
        if expected and not _size_matches(actual_size, expected):
            raise FileExistsError(
                f"Existing file has an unexpected size and will not be overwritten: {final}"
            )
        return DownloadResult(
            name=name,
            path=str(final),
            size_bytes=actual_size,
            sha256=_sha256(final),
            completed_utc=datetime.now(timezone.utc).isoformat(),
        )

    already_complete = bool(
        expected and partial.exists() and _size_matches(partial.stat().st_size, expected)
    )
    if not already_complete:
        command = [
            "curl",
            "--fail",
            "--location",
            "--retry", "12",
            "--retry-all-errors",
            "--retry-connrefused",
            "--retry-delay", "5",
            "--retry-max-time", "900",
            "--continue-at", "-",
            "--netrc-file", str(netrc),
            "--cookie", str(cookie_jar),
            "--cookie-jar", str(cookie_jar),
            "--output", str(partial),
            url,
        ]
        subprocess.run(command, check=True)
    actual_size = partial.stat().st_size
    if expected and not _size_matches(actual_size, expected):
        raise ValueError(f"Downloaded size {actual_size} differs from CMR size {expected}")
    digest = _sha256(partial)
    partial.replace(final)
    return DownloadResult(
        name=name,
        path=str(final),
        size_bytes=actual_size,
        sha256=digest,
        completed_utc=datetime.now(timezone.utc).isoformat(),
    )


def load_inventory(path: str | Path) -> dict[str, Any]:
    document = json.loads(Path(path).read_text())
    if document.get("schema_version") != 1:
        raise ValueError("Unsupported inventory schema")
    if document.get("count") != len(document.get("granules", [])):
        raise ValueError("Inventory count is inconsistent")
    return document
