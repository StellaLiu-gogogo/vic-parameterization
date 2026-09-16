#!/usr/bin/env python3
"""Assemble reproduced Nauta MPR tiles into a complete VIC candidate."""

from argparse import ArgumentParser
import json
from pathlib import Path

from vic_parameter.soil.mpr_global_assembly import assemble_nauta_mpr_global_candidate


def main() -> None:
    parser = ArgumentParser()
    parser.add_argument("tile_directory", type=Path)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("template", type=Path)
    parser.add_argument("domain", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    if args.report.exists():
        raise FileExistsError(f"Refusing to overwrite {args.report}")
    report = assemble_nauta_mpr_global_candidate(
        args.tile_directory, args.manifest, args.template, args.domain, args.output
    )
    args.report.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.report.with_suffix(args.report.suffix + ".partial")
    temporary.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(args.report)


if __name__ == "__main__":
    main()
