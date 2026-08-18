#!/usr/bin/env python3
"""Build one annual MIRCA-OS management diagnostic product."""

from __future__ import annotations

import argparse
from pathlib import Path

from vic_parameter.human_impact.mirca import (
    aggregate_arrays,
    inventory_year,
    subset_latitude,
    write_annual,
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mirca-root", type=Path, required=True)
    parser.add_argument("--year", type=int, choices=(2000, 2005, 2010, 2015, 2020), required=True)
    parser.add_argument("--output", type=Path, required=True)
    # Use enclosing boundaries; decimal approximations of cell centres can
    # otherwise exclude the first and last canonical-domain rows.
    parser.add_argument("--south", type=float, default=-56.0)
    parser.add_argument("--north", type=float, default=84.0)
    args = parser.parse_args()
    direct = args.mirca_root / str(args.year)
    directory = direct if direct.is_dir() else args.mirca_root / "Monthly_Growing_Area_Grids" / str(args.year)
    records = inventory_year(directory, args.year)
    data = subset_latitude(aggregate_arrays(records), args.south, args.north)
    write_annual(args.output, args.year, data, records)
    print(f"wrote {args.output} from {len(records)} files")


if __name__ == "__main__":
    main()
