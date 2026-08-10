#!/usr/bin/env python3
"""Create a one-day cold-start config with daily smoke-test output."""

from argparse import ArgumentParser
from pathlib import Path
import re


parser = ArgumentParser()
parser.add_argument("template", type=Path)
parser.add_argument("parameters", type=Path)
parser.add_argument("result_directory", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
if args.output.exists():
    raise FileExistsError(args.output)

replacements = {
    "STARTYEAR": "1979",
    "STARTMONTH": "1",
    "STARTDAY": "1",
    "ENDYEAR": "1979",
    "ENDMONTH": "1",
    "ENDDAY": "1",
    "PARAMETERS": str(args.parameters.resolve()),
    "RESULT_DIR": str(args.result_directory.resolve()),
    "OUTFILE": "soilgrids2_cosby_residual_image_smoke_v10",
    "AGGFREQ": "NDAYS 1",
}
state_output_keys = {
    "SAVE_STATE", "STATENAME", "STATEYEAR", "STATEMONTH", "STATEDAY",
    "STATESEC", "STATE_FORMAT",
}
seen = set()
lines = []
for raw in args.template.read_text().splitlines():
    match = re.match(r"^(\s*)([A-Z][A-Z0-9_]*)\b", raw)
    if not match:
        lines.append(raw)
        continue
    key = match.group(2)
    if key == "INIT_STATE":
        lines.append("INIT_STATE              FALSE")
        seen.add(key)
    elif key in state_output_keys:
        lines.append(f"# {key} disabled for soil cold-start smoke test")
        seen.add(key)
    elif key in replacements:
        lines.append(f"{key:<24}{replacements[key]}")
        seen.add(key)
    else:
        lines.append(raw)

required = set(replacements) | {"INIT_STATE"} | (state_output_keys - {"SAVE_STATE"})
if missing := sorted(required - seen):
    raise ValueError(f"Template keys not found: {missing}")
args.output.parent.mkdir(parents=True, exist_ok=True)
temporary = args.output.with_suffix(args.output.suffix + ".partial")
temporary.write_text("\n".join(lines) + "\n")
temporary.replace(args.output)
