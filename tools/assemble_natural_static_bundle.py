#!/usr/bin/env python3
"""Assemble one bundle-ready NAT-S parameter file from accepted components."""

from __future__ import annotations

import argparse
from pathlib import Path

from vic_parameter.bundle import VariableSource, assemble_parameter_bundle


SNOW_VARIABLES = ("elev", "AreaFract", "elevation", "Pfactor")
VEGETATION_VARIABLES = ("Cv", "Nveg", "LAI", "fcanopy", "albedo")
ROOT_VARIABLES = ("root_depth", "root_fract")
LIBRARY_VARIABLES = (
    "overstory", "rarc", "rmin", "RGL", "rad_atten", "wind_atten",
    "trunk_ratio", "wind_h", "displacement", "veg_rough",
)
REQUIRED = frozenset(SNOW_VARIABLES + VEGETATION_VARIABLES + ROOT_VARIABLES + LIBRARY_VARIABLES)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--soil-template", required=True)
    parser.add_argument("--snowbands", required=True)
    parser.add_argument("--vegetation", required=True)
    parser.add_argument("--root", required=True)
    parser.add_argument("--vegetation-library", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--root-label", required=True, choices=("Root-A", "Root-B"))
    parser.add_argument("--compression-level", type=int, default=4)
    args = parser.parse_args()

    snow = Path(args.snowbands)
    vegetation = Path(args.vegetation)
    root = Path(args.root)
    library = Path(args.vegetation_library)
    replacements = {}
    replacements.update({name: VariableSource(snow, name) for name in SNOW_VARIABLES})
    replacements.update({name: VariableSource(vegetation, name) for name in VEGETATION_VARIABLES})
    replacements.update({name: VariableSource(root, name) for name in ROOT_VARIABLES})
    replacements.update({name: VariableSource(library, name) for name in LIBRARY_VARIABLES})
    assemble_parameter_bundle(
        Path(args.soil_template), Path(args.output), replacements,
        required_replacements=REQUIRED, compression_level=args.compression_level,
    )
    # Atomic assembly is complete; append only compact provenance attributes.
    import netCDF4
    with netCDF4.Dataset(args.output, "a") as output:
        output.product_family = "VIC global 5 arc-minute natural static parameter bundle"
        output.natural_experiment = "NAT-S"
        output.root_variant = args.root_label
        output.scientific_root_default_status = (
            "primary_candidate_pending_VIC_smoke" if args.root_label == "Root-B"
            else "legacy_compatible_control"
        )


if __name__ == "__main__":
    main()
