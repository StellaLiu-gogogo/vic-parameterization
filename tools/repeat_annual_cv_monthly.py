#!/usr/bin/env python3
"""Repeat an annual land-use field into a 12-record monthly O1 control."""

import argparse
import calendar
from pathlib import Path

import netCDF4
import numpy as np


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--annual", type=Path, required=True)
    parser.add_argument("--year", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"refusing to overwrite {args.output}")
    with netCDF4.Dataset(args.annual) as source, netCDF4.Dataset(args.output, "w", format="NETCDF4") as target:
        for name, size in (("time", 12), ("veg_class", 16), ("lat", len(source.dimensions["lat"])), ("lon", len(source.dimensions["lon"]))):
            target.createDimension(name, size)
        time = target.createVariable("time", "f8", ("time",))
        time[:] = np.cumsum([0] + [calendar.monthrange(args.year, month)[1] for month in range(1, 12)])
        time.units = f"days since {args.year}-01-01 00:00:00"
        time.calendar = "standard"
        for name in ("veg_class", "lat", "lon"):
            src = source[name]
            dst = target.createVariable(name, src.dtype, src.dimensions)
            dst[:] = src[:]
            dst.setncatts({attr: src.getncattr(attr) for attr in src.ncattrs() if attr != "_FillValue"})
        coverage = target.createVariable("coverage", "f4", ("time", "veg_class", "lat", "lon"), fill_value=np.nan, zlib=True, complevel=4, shuffle=True)
        annual = np.ma.filled(source["coverage"][0], np.nan).astype(np.float32)
        coverage[:] = np.broadcast_to(annual, (12, *annual.shape))
        coverage.units = "1"
        target.product_status = "Version A Option 1 monthly-control Cv"
        target.forcing_contract = "PLUGIN_FORCE_TYPE CV coverage MONTH <prefix>"
        target.temporal_rule = "annual v5 coverage repeated exactly for all 12 months"
        target.year = args.year


if __name__ == "__main__":
    main()
