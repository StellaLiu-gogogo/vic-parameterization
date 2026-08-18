#!/usr/bin/env python3
"""Build the locked root-only Root-A NetCDF product."""

from __future__ import annotations

import argparse

from vic_parameter.root import write_root_product


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--template", required=True)
    parser.add_argument("--contract", default="configs/root_vic14_legacy5min_v1.yaml")
    parser.add_argument("--output", required=True)
    parser.add_argument("--y-chunk", type=int, default=168)
    parser.add_argument("--compression-level", type=int, default=4)
    args = parser.parse_args()
    write_root_product(
        args.template,
        args.output,
        args.contract,
        y_chunk=args.y_chunk,
        compression_level=args.compression_level,
    )


if __name__ == "__main__":
    main()

