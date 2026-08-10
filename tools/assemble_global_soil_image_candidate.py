#!/usr/bin/env python3
"""Build a complete image-driver smoke candidate without modifying the template."""

from argparse import ArgumentParser
from pathlib import Path

from vic_parameter.soil.global_assembly import assemble_global_image_candidate


def main() -> None:
    parser = ArgumentParser()
    parser.add_argument("tile_directory", type=Path)
    parser.add_argument("template_file", type=Path)
    parser.add_argument("domain_file", type=Path)
    parser.add_argument("output_file", type=Path)
    args = parser.parse_args()
    assemble_global_image_candidate(
        args.tile_directory, args.template_file, args.domain_file, args.output_file
    )


if __name__ == "__main__":
    main()
