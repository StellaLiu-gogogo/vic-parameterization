#!/usr/bin/env python3
"""Prepare an isolated VIC routing smoke configuration without running VIC."""

from __future__ import annotations

import argparse
from datetime import date, timedelta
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
    parser.add_argument("--routing-force", choices=("TRUE", "FALSE"), default="TRUE")
    parser.add_argument("--decomposition", choices=("RANDOM", "BASIN", "FILE"))
    parser.add_argument("--decomposition-parameters", type=Path)
    parser.add_argument("--extra-output-variable", action="append", default=[])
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
    if args.decomposition == "FILE":
        if args.decomposition_parameters is None or not args.decomposition_parameters.is_file():
            raise FileNotFoundError("FILE decomposition requires an existing parameter file")
    elif args.decomposition_parameters is not None:
        raise ValueError("decomposition parameters are only valid with FILE decomposition")
    run_directory = args.run_directory.resolve()
    allowed_output_root = args.allowed_output_root.resolve()
    if not run_directory.is_relative_to(allowed_output_root):
        raise ValueError(
            f"run directory {run_directory} is outside {allowed_output_root}"
        )
    result_directory = run_directory / "results"
    state_prefix = run_directory / "state" / f"{args.label}_state_"
    lines = args.template.read_text(encoding="utf-8").splitlines(keepends=True)
    start_year = int(setting_value(lines, "STARTYEAR"))
    start_month = int(setting_value(lines, "STARTMONTH"))
    try:
        end_date = date(start_year, start_month, args.end_day)
    except ValueError as error:
        raise ValueError(f"invalid end date for template month: {error}") from error
    state_date = end_date + timedelta(days=1)
    replacements = {
        "ENDYEAR": str(end_date.year),
        "ENDMONTH": str(end_date.month),
        "ENDDAY": str(args.end_day),
        "STATEYEAR": str(state_date.year),
        "STATEMONTH": str(state_date.month),
        "STATEDAY": str(state_date.day),
        # A three-day smoke never reaches the monthly aggregation boundary.
        # Daily output is required for a routing comparison to produce data.
        "AGGFREQ": "NDAYS 1",
        "STATENAME": str(state_prefix),
        "ROUTING_PARAMETERS": str(args.routing.resolve()),
        "RESULT_DIR": str(result_directory),
        "OUTFILE": args.label,
        "ROUTING_FORCE": args.routing_force,
    }
    if args.decomposition is not None:
        replacements["DECOMPOSITION"] = args.decomposition
    for key, value in replacements.items():
        replace_setting(lines, key, value)
    if args.decomposition_parameters is not None:
        existing = [
            line for line in lines
            if line.strip() and not line.lstrip().startswith("#")
            and line.split(maxsplit=1)[0] == "DECOMPOSITION_PARAMETERS"
        ]
        if existing:
            replace_setting(
                lines, "DECOMPOSITION_PARAMETERS",
                str(args.decomposition_parameters.resolve()),
            )
        else:
            lines.append(
                f"DECOMPOSITION_PARAMETERS {args.decomposition_parameters.resolve()}\n"
            )
    input_keys = ["INIT_STATE", "DOMAIN", "PARAMETERS", "ROUTING_PARAMETERS"]
    if args.decomposition == "FILE":
        input_keys.append("DECOMPOSITION_PARAMETERS")
    for input_key in input_keys:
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
    active_output_variables = {
        tokens[1]
        for line in lines
        if line.strip()
        and not line.lstrip().startswith("#")
        and (tokens := line.split())
        and tokens[0] == "OUTVAR"
        and len(tokens) > 1
    }
    for variable in args.extra_output_variable:
        if variable not in active_output_variables:
            lines.append(f"OUTVAR                  {variable}\n")
            active_output_variables.add(variable)
    args.output_config.parent.mkdir(parents=True, exist_ok=True)
    args.output_config.write_text(header + "".join(lines), encoding="utf-8")
    print(f"prepared {args.output_config}; run directory={run_directory}")


if __name__ == "__main__":
    main()
