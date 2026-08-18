#!/usr/bin/env python3
"""Build one year of daily natural VIC vegetation-history forcing."""

import argparse

from vic_parameter.veghist import write_daily_veghist_year


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--year", type=int, required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--row-block", type=int, default=8)
    parser.add_argument(
        "--dynamic-cv",
        default="outputs/natural/cv/MCD12Q1_LC_Type2_Cv_VIC14_dynamic_annual_2003_2022_domain_nogl_cv_gt_0p001_barren_fallback_v1.nc",
    )
    parser.add_argument(
        "--static-cv",
        default="outputs/natural/cv/MCD12Q1_LC_Type2_Cv_VIC14_static_2003_2022_domain_nogl_cv_gt_0p001_barren_fallback_v1.nc",
    )
    base = "outputs/vegetation/final_vic14"
    for name in ("lai", "fcanopy", "albedo"):
        parser.add_argument(
            f"--{name}-dynamic",
            default=f"{base}/{name}_VIC14_dynamic_monthly_2003_2022_domain_nogl.nc",
        )
        parser.add_argument(
            f"--{name}-static",
            default=f"{base}/{name}_VIC14_static_climatology_2003_2022_domain_nogl.nc",
        )
    args = parser.parse_args()
    dynamic = {name: getattr(args, f"{name}_dynamic") for name in ("lai", "fcanopy", "albedo")}
    static = {name: getattr(args, f"{name}_static") for name in ("lai", "fcanopy", "albedo")}
    write_daily_veghist_year(
        year=args.year,
        dynamic_paths=dynamic,
        static_paths=static,
        dynamic_cv_path=args.dynamic_cv,
        static_cv_path=args.static_cv,
        output=args.output,
        row_block=args.row_block,
    )


if __name__ == "__main__":
    main()
