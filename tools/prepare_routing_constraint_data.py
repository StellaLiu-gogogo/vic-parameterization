#!/usr/bin/env python3
"""Selectively extract and audit HydroBASINS/HydroLAKES archives."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path

from vic_parameter.routing_constraint_archive import (
    BASIN_REGIONS,
    audit_constraints,
    extract_selected_atomic,
    sha256,
    write_json_new,
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--archive-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args()
    if args.output_dir.exists():
        raise FileExistsError(f"refusing to overwrite {args.output_dir}")

    basin_shapes = []
    archives = []
    try:
        for region in BASIN_REGIONS:
            archive = args.archive_dir / f"hybas_{region}_lev01-12_v1c.zip"
            if not archive.is_file():
                raise FileNotFoundError(archive)
            destination = args.output_dir / "hydrobasins" / region
            files = extract_selected_atomic(
                archive, destination, kind="basin", region=region
            )
            basin_shapes.append(
                next(path for path in files if path.suffix.lower() == ".shp")
            )
            archives.append(archive)
        lake_archive = args.archive_dir / "HydroLAKES_polys_v10_shp.zip"
        if not lake_archive.is_file():
            raise FileNotFoundError(lake_archive)
        lake_files = extract_selected_atomic(
            lake_archive, args.output_dir / "hydrolakes", kind="lake"
        )
        lake_shape = next(
            path for path in lake_files if path.suffix.lower() == ".shp"
        )
        archives.append(lake_archive)
        audit = audit_constraints(basin_shapes, lake_shape)
        report = {
            "created_utc": datetime.now(timezone.utc).isoformat(),
            "archives_preserved": True,
            "archives": [
                {
                    "path": str(path),
                    "bytes": path.stat().st_size,
                    "sha256": sha256(path),
                }
                for path in archives
            ],
            "output_dir": str(args.output_dir),
            "audit": audit,
        }
        write_json_new(args.manifest, report)
    except Exception:
        # Keep successful region directories to make failures inspectable.  A
        # rerun must use a new output directory; it never merges partial state.
        raise


if __name__ == "__main__":
    main()
