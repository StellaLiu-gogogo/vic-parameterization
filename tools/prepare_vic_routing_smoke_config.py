#!/usr/bin/env python3
"""Prepare an isolated VIC routing smoke configuration without running VIC."""

from __future__ import annotations

import argparse
from pathlib import Path


def replace_setting(lines: list[str], key: str, value: str) -> None:
    matches = [
        index
        for index, line in enumerate(lines)
        if line.strip() and not line.lstrip().startswith("#")
        and line.split(maxsplit=1)[0] == key
    ]
    if len(matches) != 1:
        raise ValueError(f"expected exactly one active {key}, found {len(matches)}")
    lines[matches[0]] = f"{key:<24}{value}\n"


def setting_value(lines: list[str], key: str) -> str:
    values = [
        line.split()[1]
        for line in lines
        if line.strip()
        and not line.lstrip().startswith("#")
        and line.split(maxsplit=1)[0] == key
    ]
    if len(values) != 1:
        raise ValueError(f"expected exactly one active {key}, found {len(values)}")
    return values[0]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--template", type=Path, required=True)
    parser.add_argument("--routing", type=Path, required=True)
    parser.add_argument("--output-config", type=Path, required=True)
    parser.add_argument("--run-directory", type=Path, required=True)
    parser.add_argument("--label", required=True)
    parser.add_argument("--end-day", type=int, default=3)
    parser.add_argument(
        "--allowed-output-root",
        type=Path,
        required=True,
        help="All VIC result/state paths must resolve below this directory.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.output_config.exists():
        raise FileExistsError(f"refusing to overwrite {args.output_config}")
    if not args.template.is_file() or not args.routing.is_file():
        raise FileNotFoundError("template and routing candidate must exist")
    if not 1 <= args.end_day <= 28:
        raise ValueError("--end-day must be between 1 and 28")
    run_directory = args.run_directory.resolve()
    allowed_output_root = args.allowed_output_root.resolve()
    if not run_directory.is_relative_to(allowed_output_root):
        raise ValueError(
            f"run directory {run_directory} is outside {allowed_output_root}"
        )
    result_directory = run_directory / "results"
    state_prefix = run_directory / "state" / f"{args.label}_state_"
    lines = args.template.read_text(encoding="utf-8").splitlines(keepends=True)
    replacements = {
        "ENDDAY": str(args.end_day),
        "STATEDAY": str(args.end_day + 1),
        # A three-day smoke never reaches the monthly aggregation boundary.
        # Daily output is required for a routing comparison to produce data.
        "AGGFREQ": "NDAYS 1",
        "STATENAME": str(state_prefix),
        "ROUTING_PARAMETERS": str(args.routing.resolve()),
        "RESULT_DIR": str(result_directory),
        "OUTFILE": args.label,
    }
    for key, value in replacements.items():
        replace_setting(lines, key, value)
    for input_key in ("INIT_STATE", "DOMAIN", "PARAMETERS", "ROUTING_PARAMETERS"):
        input_path = Path(setting_value(lines, input_key))
        if not input_path.is_file():
            raise FileNotFoundError(f"{input_key} input is missing: {input_path}")
    for output_path in (result_directory, state_prefix.parent):
        if not output_path.resolve().is_relative_to(allowed_output_root):
            raise ValueError(f"output path is outside allowed root: {output_path}")
    header = (
        "# AUTO-GENERATED ISOLATED ROUTING SMOKE CONFIG; DO NOT EDIT OLD RUNS\n"
        f"# template={args.template.resolve()}\n"
        f"# routing_candidate={args.routing.resolve()}\n"
    )
    args.output_config.parent.mkdir(parents=True, exist_ok=True)
    args.output_config.write_text(header + "".join(lines), encoding="utf-8")
    print(f"prepared {args.output_config}; run directory={run_directory}")


if __name__ == "__main__":
    main()
