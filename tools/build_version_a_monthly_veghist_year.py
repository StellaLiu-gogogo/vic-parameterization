#!/usr/bin/env python3
"""Build one year of Version A 16-class monthly vegetation history."""

import argparse
import json
from pathlib import Path

from vic_parameter.human_impact.veghist import VARIABLES, write_monthly_veghist_year


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--year", required=True, type=int)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--row-block", type=int, default=16)
    parser.add_argument("--crop", default="work/human_impact/crop_canopy/HumanImpact_VersionA_B2_crop_tiles_union_dynamic_2003_2022.nc")
    parser.add_argument("--static", default="work/human_impact/version_a_16class/HumanImpact_VersionA_B4_static_vegetation_16class_v4.nc")
    parser.add_argument("--b3", default="work/human_impact/numerical_barren/HumanImpact_VersionA_B3_numerical_barren_v1.nc")
    base = "outputs/vegetation/final_vic14"
    for name in VARIABLES:
        parser.add_argument(f"--natural-{name}", default=f"{base}/{name}_VIC14_dynamic_monthly_2003_2022_domain_nogl.nc")
    args = parser.parse_args()
    if args.manifest.exists():
        raise FileExistsError(f"refusing to overwrite {args.manifest}")
    paths = {name: getattr(args, f"natural_{name}") for name in VARIABLES}
    counts = write_monthly_veghist_year(
        year=args.year, natural_paths=paths, crop_path=args.crop, static_path=args.static,
        b3_path=args.b3, output=args.output, row_block=args.row_block,
    )
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    args.manifest.write_text(json.dumps({
        "schema_version": 1, "status": "built_pending_QA", "year": args.year,
        "output": str(args.output.resolve()), "provenance_counts": counts,
        "sources": {"natural": paths, "crop": args.crop, "static": args.static, "b3": args.b3},
    }, indent=2) + "\n")


if __name__ == "__main__":
    main()
