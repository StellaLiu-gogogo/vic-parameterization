#!/usr/bin/env python3
"""Build MIRCA-OS v2 management-ratio snapshots from official MMCAG rasters."""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from vic_parameter.human_impact.management import management_fractions, read_to_domain, write_snapshot


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--extracted-root", type=Path, required=True)
    parser.add_argument("--domain", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    args = parser.parse_args()

    for year in (2000, 2005, 2010, 2015, 2020):
        root = args.extracted_root / "Maximum Monthly Cropped Area Grids" / str(year) / "5-arcminute"
        ir_source = root / f"MIRCA-OS_{year}_ir_v2.tif"
        rf_source = root / f"MIRCA-OS_{year}_rf_v2.tif"
        lat, lon, ir, active = read_to_domain(ir_source, args.domain)
        rf_lat, rf_lon, rf, rf_active = read_to_domain(rf_source, args.domain)
        if not np.array_equal(lat, rf_lat) or not np.array_equal(lon, rf_lon):
            raise ValueError(f"ir/rf coordinates differ for {year}")
        if not np.array_equal(active, rf_active):
            raise ValueError(f"ir/rf active masks differ for {year}")
        output = args.output_root / f"MIRCA-OS_management_ratios_{year}_5min_domain_nogl.nc"
        write_snapshot(output, year, lat, lon, management_fractions(ir, rf), ir_source, rf_source)
        print(f"wrote {output}")


if __name__ == "__main__":
    main()
