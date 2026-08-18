#!/usr/bin/env python3
import argparse

from vic_parameter.vegetation_library import write_vegetation_library


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--template", required=True)
    parser.add_argument("--contract", default="configs/vegetation_library_vic14_legacy5min_v1.yaml")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    write_vegetation_library(args.template, args.output, args.contract)


if __name__ == "__main__":
    main()

