#!/usr/bin/env python3
"""Cache the naturalised discharge climatology used to size dam service networks.

The raw monthly VIC output is ~11 GB; every downstream tool only needs its
long-term mean, so it is reduced once into a small 2D file.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from netCDF4 import Dataset

from vic_parameter.dams.inputs import load_discharge

REPO = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = Path(
    "/lustre/nobackup/WUR/ESG/liu297/vic_global/00pre_analysis/downscaling5min/"
    "07TestRun/results/nat_g_r_s1_monthly_20250318_110839.1979-01.nc"
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-nc", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--variable", default="OUT_DISCHARGE")
    parser.add_argument("--output", type=Path,
                        default=REPO / "data/dams/mean_discharge_5min_1979-2010.nc")
    parser.add_argument("--overwrite", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.output.exists() and not args.overwrite:
        raise SystemExit(f"{args.output} exists; pass --overwrite to replace it")

    mean = load_discharge(args.source_nc, args.variable)
    with Dataset(str(args.source_nc)) as source:
        lat = np.asarray(source.variables["lat"][:])
        lon = np.asarray(source.variables["lon"][:])
        n_time = source.variables[args.variable].shape[0]

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with Dataset(str(args.output), "w") as out:
        out.createDimension("lat", lat.size)
        out.createDimension("lon", lon.size)
        out.createVariable("lat", "f8", ("lat",))[:] = lat
        out.createVariable("lon", "f8", ("lon",))[:] = lon
        variable = out.createVariable(
            args.variable, "f8", ("lat", "lon"), zlib=True, complevel=4, fill_value=np.nan
        )
        variable[:] = mean
        variable.units = "m3 s-1"
        variable.long_name = "long-term mean naturalised discharge"
        out.source = f"time mean of {n_time} steps from {args.source_nc.name}"

    print(f"wrote {args.output} ({args.output.stat().st_size / 1e6:.1f} MB), "
          f"{int(np.nansum(mean > 0))} cells with positive mean discharge")


if __name__ == "__main__":
    main()
