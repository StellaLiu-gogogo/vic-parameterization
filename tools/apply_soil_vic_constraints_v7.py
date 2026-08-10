#!/usr/bin/env python3
from argparse import ArgumentParser
import json
from pathlib import Path

import xarray as xr

from vic_parameter.netcdf import write_netcdf_atomic
from vic_parameter.soil.vic_constraints import apply_vic_moisture_constraints


parser = ArgumentParser()
parser.add_argument("input", type=Path)
parser.add_argument("defaults", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
with xr.open_dataset(args.input, decode_cf=False) as source:
    output = apply_vic_moisture_constraints(source.load(), json.loads(args.defaults.read_text()))
write_netcdf_atomic(output, args.output)
