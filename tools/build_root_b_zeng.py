#!/usr/bin/env python3
"""Build the soil-dependent Zeng (2001) Root-B product."""

from __future__ import annotations

import argparse

from vic_parameter.root_zeng import write_zeng_root_product


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--soil", required=True)
    parser.add_argument("--contract", default="configs/root_zeng2001_igbp_v1.yaml")
    parser.add_argument("--output", required=True)
    parser.add_argument("--y-chunk", type=int, default=84)
    parser.add_argument("--compression-level", type=int, default=4)
    args = parser.parse_args()
    write_zeng_root_product(
        args.soil,
        args.output,
        args.contract,
        y_chunk=args.y_chunk,
        compression_level=args.compression_level,
    )


if __name__ == "__main__":
    main()
