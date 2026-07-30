#!/usr/bin/env python3
"""Read-only eligibility audit before deleting one raw global albedo year."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import netCDF4

TILE_REPORT_RE = re.compile(r"^MCD43A3_(\d{4})_(h\d{2}v\d{2})\.json$")


def tile_download_reports(directory: Path, year: int) -> list[Path]:
    """Return only per-tile reports, excluding the annual all-tiles audit."""
    reports: list[Path] = []
    for path in directory.glob(f"MCD43A3_{year}_*.json"):
        match = TILE_REPORT_RE.fullmatch(path.name)
        if match and int(match.group(1)) == year:
            reports.append(path)
    return sorted(reports)


def report_is_complete(path: Path) -> bool:
    try:
        payload = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return False
    return payload.get("complete") is True


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--year", type=int, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    if not 2003 <= args.year <= 2022:
        raise ValueError(args.year)

    root = Path("manifests/verification/global_albedo_2003_2022")
    downloads = tile_download_reports(root / "downloads", args.year)
    complete_downloads = sum(report_is_complete(path) for path in downloads)
    annual_download_audit = (
        root / "downloads" / f"MCD43A3_{args.year}_all_tiles_audit.json"
    )
    annual_download_audit_complete = (
        annual_download_audit.is_file()
        and report_is_complete(annual_download_audit)
    )
    aggregations = list(
        (root / "aggregation").glob(f"MCD43A3_{args.year}_h??v??.json")
    )
    tile_files = list(
        Path("work/modis_regrid/global_albedo_2003_2022/by_tile/MCD43A3").glob(
            f"MCD43A3_{args.year}_h??v??_monthly.nc"
        )
    )
    mosaic = Path(
        f"work/modis_regrid/global_albedo_2003_2022/mosaic/"
        f"MCD43A3_{args.year}_global_monthly.nc"
    )
    qa = Path(
        f"work/modis_regrid/global_albedo_2003_2022/qa/"
        f"MCD43A3_{args.year}_global_qa.nc"
    )
    qa_report = (
        root / "mosaic" / f"MCD43A3_{args.year}_global_qa.json"
    )

    readable = 0
    for path in tile_files:
        with netCDF4.Dataset(path) as dataset:
            if (
                len(dataset.dimensions["month"]) != 12
                or len(dataset.dimensions["veg_class"]) != 16
            ):
                raise ValueError(path)
        readable += 1
    for path in (mosaic, qa):
        if path.is_file():
            with netCDF4.Dataset(path):
                pass

    checks = {
        "download_reports": len(downloads),
        "complete_download_reports": complete_downloads,
        "annual_download_audit": annual_download_audit.is_file(),
        "annual_download_audit_complete": annual_download_audit_complete,
        "aggregation_reports": len(aggregations),
        "tile_netcdf": len(tile_files),
        "readable_tile_netcdf": readable,
        "mosaic": mosaic.is_file(),
        "qa_netcdf": qa.is_file(),
        "qa_report": qa_report.is_file(),
    }
    eligible = all(
        (
            checks["download_reports"] == 288,
            checks["complete_download_reports"] == 288,
            checks["annual_download_audit_complete"],
            checks["aggregation_reports"] == 288,
            checks["tile_netcdf"] == 288,
            checks["readable_tile_netcdf"] == 288,
            checks["mosaic"],
            checks["qa_netcdf"],
            checks["qa_report"],
        )
    )
    payload = {
        "year": args.year,
        "eligible_for_raw_hdf_cleanup": eligible,
        "checks": checks,
        "note": "Read-only audit; this tool never deletes files.",
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    if args.report.exists():
        raise FileExistsError(args.report)
    args.report.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    print(json.dumps(payload, sort_keys=True))
    if not eligible:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
