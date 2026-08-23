#!/usr/bin/env python3
"""Write the VIC dam parameter NetCDF for one tier.

Replaces the legacy ``08GenerateDamParams.py`` / ``09.py`` writers.  See
:mod:`vic_parameter.dams.writer` for the plugin contract and for why the year
handling and bounding-box writes are the way they are.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from vic_parameter.dams.inputs import load_discharge, load_grid, snap_to_grid
from vic_parameter.dams.service import trace_service_network
from vic_parameter.dams.writer import (
    DAM_TYPE_GLOBAL,
    DAM_TYPE_LOCAL,
    DEFAULT_BUILD_YEAR,
    DamParameterWriter,
    clamp_years,
)

DAM_ROOT = Path(
    "/lustre/nobackup/WUR/ESG/liu297/vic_global/00pre_analysis/downscaling5min/"
    "08HumanImpact/01Dam"
)
NAT_INPUT = Path("/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input")
REPO = Path(__file__).resolve().parents[1]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tier", required=True, help="Tier name, e.g. T3_extended")
    parser.add_argument("--table-root", type=Path,
                        default=REPO / "candidates/dams/dam_parameter_candidate_v1")
    parser.add_argument("--output-root", type=Path,
                        default=REPO / "outputs/human_impact/dam_parameter_candidate_v1")
    parser.add_argument("--manifest-root", type=Path,
                        default=REPO / "manifests/human_impact/dams")
    parser.add_argument("--domain-nc", type=Path, default=NAT_INPUT / "vic_global_5min_domain_nogl.nc")
    parser.add_argument("--routing-nc", type=Path,
                        default=NAT_INPUT / "vic_global_5min_routing_param_wbt.nc")
    parser.add_argument("--discharge-nc", type=Path,
                        default=REPO / "data/dams/mean_discharge_5min_1979-2010.nc")
    parser.add_argument("--discharge-var", default="OUT_DISCHARGE")
    parser.add_argument("--min-frac", type=float, default=0.1)
    parser.add_argument("--max-service", type=int, default=1000)
    parser.add_argument("--default-year", type=int, default=DEFAULT_BUILD_YEAR)
    parser.add_argument("--complevel", type=int, default=4)
    parser.add_argument("--overwrite", action="store_true")
    return parser.parse_args()


def load_tables(table_dir: Path) -> pd.DataFrame:
    frames = []
    for filename, dam_type in (
        ("globalDamsMerge.csv", DAM_TYPE_GLOBAL),
        ("localDamsMerge.csv", DAM_TYPE_LOCAL),
    ):
        path = table_dir / filename
        if not path.exists():
            continue
        table = pd.read_csv(path)
        if len(table):
            table["DAM_TYPE_FLAG"] = dam_type
            frames.append(table)
    if not frames:
        raise SystemExit(f"no dam tables under {table_dir}; run build_dam_tier_tables.py first")
    # capacity-descending, so a truncated file always keeps the largest reservoirs
    return pd.concat(frames, ignore_index=True).sort_values("CAP_MCM", ascending=False).reset_index(drop=True)


def main() -> None:
    args = parse_args()
    output = args.output_root / args.tier / f"dam_params_5min_{args.tier}.nc"
    if output.exists() and not args.overwrite:
        raise SystemExit(f"{output} exists; pass --overwrite to replace it")

    grid = load_grid(args.domain_nc, args.routing_nc)
    discharge = load_discharge(args.discharge_nc, args.discharge_var)
    if discharge.shape != grid.shape:
        raise SystemExit(f"discharge shape {discharge.shape} != grid {grid.shape}")
    print(f"grid {grid.shape}, {grid.n_active} active cells, "
          f"{int(np.nansum(discharge > 0))} cells with positive mean discharge")

    dams = load_tables(args.table_root / args.tier)
    n_dam = len(dams)
    print(f"{args.tier}: {n_dam} dam_class entries")

    rows, cols = snap_to_grid(
        dams["MODEL_LAT_DD"].to_numpy(), dams["MODEL_LONG_DD"].to_numpy(), grid.lat, grid.lon
    )
    dam_ids = grid.id_map[rows, cols]
    if (dam_ids <= 0).any():
        raise SystemExit(
            f"{int((dam_ids <= 0).sum())} dams fall outside the active domain; "
            "rebuild the tier tables with build_dam_tier_tables.py"
        )

    years = clamp_years(
        pd.to_numeric(dams["YEAR"], errors="coerce").to_numpy(dtype=float), args.default_year
    )
    capacities = pd.to_numeric(dams["CAP_MCM"], errors="coerce").fillna(0.0).to_numpy()
    inflow = (
        pd.to_numeric(dams["MODEL_AREA_FRAC"], errors="coerce").fillna(1.0).clip(0.0, 1.0).to_numpy()
    )
    types = dams["DAM_TYPE_FLAG"].to_numpy(dtype=int)

    output.parent.mkdir(parents=True, exist_ok=True)
    started = time.time()
    with DamParameterWriter(
        output, grid.lat, grid.lon, grid.id_map, n_dam, complevel=args.complevel
    ) as writer:
        for index in range(n_dam):
            network = trace_service_network(
                int(rows[index]), int(cols[index]), discharge, grid.next_flat, grid.mask,
                min_frac=args.min_frac, max_service=args.max_service,
            )
            writer.write_dam(
                index,
                dam_id=int(dam_ids[index]),
                dam_type=int(types[index]),
                year=int(years[index]),
                capacity=float(capacities[index]),
                inflow_fraction=float(inflow[index]),
                network=network,
            )
            if (index + 1) % 1000 == 0:
                print(f"  {index + 1}/{n_dam} dams ({time.time() - started:.0f}s)")
        writer.set_attributes(
            Description=f"VIC dam parameters, 5 arcmin, tier {args.tier}.",
            tier=args.tier,
            product_id="human_impact_dam_parameter_5min_candidate_v1",
            generator="tools/build_dam_parameter_candidate.py",
            min_frac=args.min_frac,
            default_build_year=args.default_year,
            source_domain=str(args.domain_nc),
            source_routing=str(args.routing_nc),
            source_discharge=str(args.discharge_nc),
        )
        n_service = writer.n_service.copy()
        bbox_cells = writer.bbox_cells

    report = {
        "tier": args.tier,
        "output": str(output),
        "n_dam_class": int(n_dam),
        "n_global": int((types == DAM_TYPE_GLOBAL).sum()),
        "n_local": int((types == DAM_TYPE_LOCAL).sum()),
        "Nservice_sum": int(n_service.sum()),
        "Nservice_mean": float(n_service.mean()),
        "Nservice_max": int(n_service.max()),
        "Nservice_eq1": int((n_service == 1).sum()),
        "n_duplicate_cell_ids": int(n_dam - len(np.unique(dam_ids))),
        "year_min": int(years.min()),
        "year_max": int(years.max()),
        "n_year_defaulted": int((years == args.default_year).sum()),
        "capacity_hm3": float(capacities.sum()),
        "file_size_MB": round(output.stat().st_size / 1e6, 1),
        "bbox_cells_written": int(bbox_cells),
        "seconds": round(time.time() - started, 1),
    }
    args.manifest_root.mkdir(parents=True, exist_ok=True)
    (args.manifest_root / f"{args.tier}_parameter_build.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
