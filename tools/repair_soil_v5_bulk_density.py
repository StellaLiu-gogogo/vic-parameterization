#!/usr/bin/env python3
"""Create a new tile with isolated active bdod gaps repaired."""

from argparse import ArgumentParser
from pathlib import Path

import xarray as xr

from vic_parameter.netcdf import write_netcdf_atomic
from vic_parameter.soil.bulk_density_repair import repair_missing_bulk_density


parser = ArgumentParser()
parser.add_argument("input", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
with xr.open_dataset(args.input) as source:
    repaired = repair_missing_bulk_density(source.load())
write_netcdf_atomic(repaired, args.output)
