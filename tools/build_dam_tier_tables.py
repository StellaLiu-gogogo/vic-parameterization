#!/usr/bin/env python3
"""Build the tiered per-cell dam tables from the corrected GDW database.

Replaces the legacy ``02FilteringDams.py`` + ``03SaveCombination.py`` pair with
one reproducible step per tier, and drops dams whose snapped cell is outside the
VIC domain mask -- those can never be matched by the plugin.

Writes one directory per tier holding ``{global,local}DamsMerge.csv`` (the
writer's input), the unmerged selections for traceability, and a manifest.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from vic_parameter.dams.inputs import load_domain_mask, snap_to_grid
from vic_parameter.dams.selection import (
    TIERS_V1,
    coerce_numeric,
    merge_records_per_cell,
    select_records,
    split_local_global,
)
from vic_parameter.dams.writer import DEFAULT_BUILD_YEAR

DAM_ROOT = Path(
    "/lustre/nobackup/WUR/ESG/liu297/vic_global/00pre_analysis/downscaling5min/"
    "08HumanImpact/01Dam"
)
NAT_INPUT = Path("/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input")
REPO = Path(__file__).resolve().parents[1]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gdw-csv", type=Path,
                        default=DAM_ROOT / "Data/GDW_reservoirs_corrected_5min.csv")
    parser.add_argument("--domain-nc", type=Path,
                        default=NAT_INPUT / "vic_global_5min_domain_nogl.nc")
    parser.add_argument("--output-root", type=Path,
                        default=REPO / "candidates/dams/dam_parameter_candidate_v1")
    parser.add_argument("--manifest-root", type=Path,
                        default=REPO / "manifests/human_impact/dams")
    parser.add_argument("--tiers", nargs="*", default=list(TIERS_V1))
    parser.add_argument("--match-max", type=float, default=None,
                        help="Optional MODEL_CATCH_FRAC cap; off by default, see the module docstring")
    parser.add_argument("--default-year", type=int, default=DEFAULT_BUILD_YEAR)
    parser.add_argument("--overwrite", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    unknown = [name for name in args.tiers if name not in TIERS_V1]
    if unknown:
        raise SystemExit(f"unknown tiers {unknown}; known: {list(TIERS_V1)}")

    mask, lat, lon, _ = load_domain_mask(args.domain_nc)
    print(f"domain: {int(mask.sum())} active cells on {mask.shape}")

    frame = coerce_numeric(pd.read_csv(args.gdw_csv, low_memory=False))
    frame = frame[frame["MODEL_LONG_DD"].notna() & frame["MODEL_LAT_DD"].notna()]
    rows, cols = snap_to_grid(frame["MODEL_LAT_DD"].to_numpy(), frame["MODEL_LONG_DD"].to_numpy(), lat, lon)
    in_mask = mask[rows, cols]
    total_capacity = float(frame["CAP_MCM"].sum())
    print(f"GDW records: {len(frame)}, {int(in_mask.sum())} inside the domain mask")

    args.manifest_root.mkdir(parents=True, exist_ok=True)
    summary = {}
    for name in args.tiers:
        tier = TIERS_V1[name]
        selected = select_records(frame, tier, in_mask=in_mask, match_max=args.match_max)
        local_raw, global_raw = split_local_global(selected)
        local = merge_records_per_cell(local_raw) if len(local_raw) else pd.DataFrame()
        merged_global = merge_records_per_cell(global_raw) if len(global_raw) else pd.DataFrame()
        if len(merged_global):
            # a global dam sits on the routed river and takes the full cell inflow
            merged_global["MODEL_AREA_FRAC"] = 1.0

        unknown_year = int(sum(table["YEAR"].isna().sum() for table in (merged_global, local) if len(table)))
        for table in (merged_global, local):
            if len(table):
                table["YEAR"] = table["YEAR"].fillna(args.default_year).astype(int)

        out_dir = args.output_root / name
        if out_dir.exists() and any(out_dir.iterdir()) and not args.overwrite:
            raise SystemExit(f"{out_dir} already populated; pass --overwrite to replace it")
        out_dir.mkdir(parents=True, exist_ok=True)
        merged_global.to_csv(out_dir / "globalDamsMerge.csv", index=False)
        local.to_csv(out_dir / "localDamsMerge.csv", index=False)
        global_raw.to_csv(out_dir / "globalDams.csv", index=False)
        local_raw.to_csv(out_dir / "localDams.csv", index=False)

        n_cells = selected.groupby(["MODEL_LONG_DD", "MODEL_LAT_DD"]).ngroups
        manifest = {
            "tier": name,
            "label": tier.label,
            "quality_max": tier.quality_max,
            "dor_min": tier.dor_min,
            "cap_min": tier.cap_min,
            "match_max": args.match_max,
            "default_year": args.default_year,
            "source_csv": str(args.gdw_csv),
            "domain_nc": str(args.domain_nc),
            "table_dir": str(out_dir),
            "n_records": int(len(selected)),
            "n_dam_class": int(len(merged_global) + len(local)),
            "n_global": int(len(merged_global)),
            "n_local": int(len(local)),
            "n_distinct_cells": int(n_cells),
            "n_cells_with_both_types": int(len(merged_global) + len(local) - n_cells),
            "n_unknown_year": unknown_year,
            "capacity_hm3": float(selected["CAP_MCM"].sum()),
            "capacity_frac_of_gdw": float(selected["CAP_MCM"].sum() / total_capacity),
            "n_countries": int(selected["COUNTRY"].nunique()),
            "median_catch_frac": float(selected["MODEL_CATCH_FRAC"].median()),
            "frac_catch_frac_gt5": float((selected["MODEL_CATCH_FRAC"] > 5).mean()),
        }
        (args.manifest_root / f"{name}_selection.json").write_text(json.dumps(manifest, indent=2))
        summary[name] = manifest
        print(f"{name:14s} records={manifest['n_records']:6d} "
              f"dam_class={manifest['n_dam_class']:6d} "
              f"(global {manifest['n_global']:5d} / local {manifest['n_local']:5d}) "
              f"storage={100 * manifest['capacity_frac_of_gdw']:5.1f}%")

    (args.manifest_root / "tier_selection_summary.json").write_text(json.dumps(summary, indent=2))
    print(f"wrote {args.manifest_root / 'tier_selection_summary.json'}")


if __name__ == "__main__":
    main()
