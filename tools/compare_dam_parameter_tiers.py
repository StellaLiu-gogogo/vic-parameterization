#!/usr/bin/env python3
"""Compare the dam parameter tiers side by side.

Re-walks each tier's service network from the tables rather than re-reading the
3D arrays -- seconds instead of tens of minutes -- and reports dam counts,
storage coverage, spatial spread and how much of the modelled surface-water
demand ends up inside a serviced cell.  Writes a markdown table, a JSON blob and
one service-coverage map per tier.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from vic_parameter.dams.inputs import load_discharge, load_grid, snap_to_grid
from vic_parameter.dams.selection import TIERS_V1
from vic_parameter.dams.service import trace_service_network

NAT_INPUT = Path("/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input")
REPO = Path(__file__).resolve().parents[1]
DEFAULT_DEMAND = Path(
    "/lustre/backup/WUR/ESG/marin052/waterUseForcing/domestic/output/ssp126/"
    "domwith_ssp126_5arcmin_mm_day_2015.nc"
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tiers", nargs="*", default=list(TIERS_V1))
    parser.add_argument("--table-root", type=Path,
                        default=REPO / "candidates/dams/dam_parameter_candidate_v1")
    parser.add_argument("--manifest-root", type=Path, default=REPO / "manifests/human_impact/dams")
    parser.add_argument("--diagnostics-root", type=Path, default=REPO / "diagnostics/human_impact/dams")
    parser.add_argument("--domain-nc", type=Path, default=NAT_INPUT / "vic_global_5min_domain_nogl.nc")
    parser.add_argument("--routing-nc", type=Path,
                        default=NAT_INPUT / "vic_global_5min_routing_param_wbt.nc")
    parser.add_argument("--discharge-nc", type=Path,
                        default=REPO / "data/dams/mean_discharge_5min_1979-2010.nc")
    parser.add_argument("--demand-nc", type=Path, default=DEFAULT_DEMAND,
                        help="Any gridded surface-water demand; weights the coverage metric only")
    parser.add_argument("--demand-var", default="demand")
    parser.add_argument("--min-frac", type=float, default=0.1)
    parser.add_argument("--max-service", type=int, default=1000)
    parser.add_argument("--out-md", type=Path,
                        default=REPO / "docs/HumanImpact_Dam参数分级对比表.md")
    parser.add_argument("--maps", action="store_true")
    return parser.parse_args()


def service_count(dams, grid, discharge, min_frac, max_service):
    counts = np.zeros(grid.shape, dtype=np.int32)
    rows, cols = snap_to_grid(
        dams["MODEL_LAT_DD"].to_numpy(), dams["MODEL_LONG_DD"].to_numpy(), grid.lat, grid.lon
    )
    sizes = np.zeros(len(dams), dtype=int)
    for index in range(len(dams)):
        network = trace_service_network(
            int(rows[index]), int(cols[index]), discharge, grid.next_flat, grid.mask,
            min_frac=min_frac, max_service=max_service,
        )
        counts[network.rows, network.cols] += 1
        sizes[index] = len(network)
    return counts, sizes


def main() -> None:
    args = parse_args()
    grid = load_grid(args.domain_nc, args.routing_nc)
    discharge = load_discharge(args.discharge_nc)

    demand = None
    if args.demand_nc.exists():
        try:
            raw = load_discharge(args.demand_nc, args.demand_var)
            demand = np.where(np.isfinite(raw) & grid.mask, raw, 0.0) * grid.area
            print(f"demand weighting from {args.demand_nc.name}")
        except Exception as error:  # noqa: BLE001 - a missing weight is not fatal
            print(f"demand file unusable ({error}); reporting cell counts only")

    rows = []
    for tier in args.tiers:
        manifest = json.loads((args.manifest_root / f"{tier}_selection.json").read_text())
        build_path = args.manifest_root / f"{tier}_parameter_build.json"
        build = json.loads(build_path.read_text()) if build_path.exists() else {}

        frames = []
        for filename in ("globalDamsMerge.csv", "localDamsMerge.csv"):
            path = args.table_root / tier / filename
            if path.exists():
                table = pd.read_csv(path)
                if len(table):
                    frames.append(table)
        dams = pd.concat(frames, ignore_index=True)
        counts, sizes = service_count(dams, grid, discharge, args.min_frac, args.max_service)
        served = counts > 0

        rows.append({
            "tier": tier,
            "label": manifest["label"],
            "quality_max": manifest["quality_max"],
            "dor_min": manifest["dor_min"],
            "cap_min": manifest["cap_min"],
            "n_records": manifest["n_records"],
            "n_dam_class": manifest["n_dam_class"],
            "n_global": manifest["n_global"],
            "n_local": manifest["n_local"],
            "n_countries": manifest["n_countries"],
            "n_unknown_year": manifest["n_unknown_year"],
            "storage_hm3": manifest["capacity_hm3"],
            "storage_frac": manifest["capacity_frac_of_gdw"],
            "serviced_cells": int(served.sum()),
            "serviced_cell_frac": float(served.sum() / grid.n_active),
            "serviced_demand_frac": (
                float(demand[served].sum() / demand.sum())
                if demand is not None and demand.sum() > 0 else float("nan")
            ),
            "serviced_discharge_frac": float(
                np.nansum(discharge[served]) / np.nansum(np.where(grid.mask, discharge, np.nan))
            ),
            "Nservice_sum": int(sizes.sum()),
            "Nservice_mean": float(sizes.mean()),
            "file_MB": build.get("file_size_MB"),
            "build_seconds": build.get("seconds"),
        })
        print(f"{tier}: {manifest['n_dam_class']} dams, {int(served.sum())} serviced cells "
              f"({100 * served.sum() / grid.n_active:.2f}% of active)")

        if args.maps:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt

            args.diagnostics_root.mkdir(parents=True, exist_ok=True)
            extent = [grid.lon[0], grid.lon[-1], grid.lat[0], grid.lat[-1]]
            figure, axis = plt.subplots(figsize=(15, 6))
            axis.imshow(np.where(grid.mask, 0.15, np.nan), origin="lower", cmap="Greys",
                        vmin=0, vmax=1, extent=extent)
            image = axis.imshow(np.where(served, np.minimum(counts, 10), np.nan),
                                origin="lower", cmap="viridis", extent=extent)
            plt.colorbar(image, ax=axis, shrink=0.7, label="dams servicing the cell")
            axis.set_title(f"{tier}: {manifest['n_dam_class']} dams, {int(served.sum())} serviced "
                           f"cells ({100 * served.sum() / grid.n_active:.2f}% of domain)")
            figure.tight_layout()
            figure.savefig(args.diagnostics_root / f"{tier}_service_coverage.png", dpi=140)
            plt.close(figure)

    frame = pd.DataFrame(rows)
    args.manifest_root.mkdir(parents=True, exist_ok=True)
    (args.manifest_root / "tier_comparison.json").write_text(json.dumps(rows, indent=2))

    def percent(value: float) -> str:
        return "n/a" if not np.isfinite(value) else f"{100 * value:.2f}%"

    lines = [
        "# Dam 参数分级对比",
        "",
        "由 `tools/compare_dam_parameter_tiers.py` 生成，请勿手工编辑。",
        "",
        f"Domain: {grid.n_active} active 5 arcmin cells。"
        f"Service walk 在 dam/cell 平均流量比低于 {args.min_frac} 时停止。",
        "",
        "| metric | " + " | ".join(frame.tier) + " |",
        "|---|" + "---|" * len(frame),
    ]

    def row(title: str, values) -> None:
        lines.append(f"| {title} | " + " | ".join(str(value) for value in values) + " |")

    row("what it is", frame.label)
    row("QUALITY <=", frame.quality_max)
    row("DOR_PC >=", frame.dor_min)
    row("CAP_MCM >=", frame.cap_min)
    row("GDW records kept", frame.n_records)
    row("**dam_class (VIC NDAMTYPES)**", frame.n_dam_class)
    row("global / local", [f"{a} / {b}" for a, b in zip(frame.n_global, frame.n_local)])
    row("countries", frame.n_countries)
    row("storage (km3)", (frame.storage_hm3 / 1000).round(0).astype(int))
    row("share of GDW instream storage", [percent(v) for v in frame.storage_frac])
    row("dams with no GDW year", frame.n_unknown_year)
    row("serviced cells", frame.serviced_cells)
    row("share of active cells serviced", [percent(v) for v in frame.serviced_cell_frac])
    row("share of surface demand serviced", [percent(v) for v in frame.serviced_demand_frac])
    row("share of river discharge serviced", [percent(v) for v in frame.serviced_discharge_frac])
    row("sum(Nservice)", frame.Nservice_sum)
    row("mean Nservice", frame.Nservice_mean.round(1))
    row("parameter file (MB)", frame.file_MB)
    row("build time (s)", frame.build_seconds)

    args.out_md.parent.mkdir(parents=True, exist_ok=True)
    args.out_md.write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    print(f"\nwrote {args.out_md}")


if __name__ == "__main__":
    main()
