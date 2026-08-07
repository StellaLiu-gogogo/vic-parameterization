#!/usr/bin/env python3
"""Summarize Candidate-L unmet cropland increments spatially."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from netCDF4 import Dataset

from analyze_mirca_only_cropland import REGIONS


EXTRA_REGIONS = {
    "Southeast Asia": (90, 150, -12, 25),
    "Sub-Saharan Africa": (-20, 52, -35, 15),
}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--domain", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"refusing to overwrite {args.output}")
    with Dataset(args.domain) as domain:
        area_ha = np.asarray(domain["area"][:], dtype=np.float64) / 1.0e4
    report = {"candidate": "L", "regions": {**REGIONS, **EXTRA_REGIONS}, "years": []}
    for year in (2005, 2010, 2015):
        path = args.root / f"MODIS_MIRCA_cropland_reconciliation_LMU_{year}_VIC14_domain_nogl.nc"
        with Dataset(path) as dataset:
            lat = np.asarray(dataset["lat"][:])
            lon = np.asarray(dataset["lon"][:])
            unmet_ha = np.ma.filled(dataset["unmet_increment"][0], 0) * area_ha
        lon_grid, lat_grid = np.meshgrid(lon, lat)
        regional = {}
        for name, (west, east, south, north) in report["regions"].items():
            selected = (
                (lon_grid >= west) & (lon_grid <= east)
                & (lat_grid >= south) & (lat_grid <= north)
            )
            regional[name] = {
                "unmet_area_ha": float(unmet_ha[selected].sum(dtype=np.float64)),
                "cells_gt_1ha": int(np.sum(selected & (unmet_ha > 1))),
            }
        hotspots = []
        for south in range(-55, 85, 5):
            for west in range(-180, 180, 5):
                selected = (
                    (lon_grid >= west) & (lon_grid < west + 5)
                    & (lat_grid >= south) & (lat_grid < south + 5)
                )
                value = float(unmet_ha[selected].sum(dtype=np.float64))
                if value > 0:
                    hotspots.append(
                        {"west": west, "east": west + 5, "south": south, "north": south + 5, "unmet_area_ha": value}
                    )
        hotspots.sort(key=lambda item: item["unmet_area_ha"], reverse=True)
        report["years"].append(
            {
                "year": year,
                "global_unmet_area_ha": float(unmet_ha.sum(dtype=np.float64)),
                "global_cells_gt_1ha": int(np.sum(unmet_ha > 1)),
                "regional": regional,
                "top_5degree_hotspots": hotspots[:10],
            }
        )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    partial = args.output.with_suffix(args.output.suffix + ".partial")
    partial.write_text(json.dumps(report, indent=2) + "\n")
    partial.replace(args.output)
    print(f"wrote {args.output}")


if __name__ == "__main__":
    main()
