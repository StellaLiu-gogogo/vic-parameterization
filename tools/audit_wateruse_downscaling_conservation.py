#!/usr/bin/env python3
"""Quantify where mass is lost in the legacy 0.5-degree -> 5-arcmin downscaling.

The legacy chain is ``remapcon`` (which replicates the 0.5-degree value into
each of the 36 child cells) followed by a multiplication with population
downscaling factors that sum to 1 within the parent cell.  That is conservative
in principle, but two things break it: the model domain drops cells (Greenland,
ocean, latitudes outside -56..84), and the population factor is NaN wherever the
parent cell holds no population, after which ``setmisstoc,0`` silently discards
the demand.

This tool separates those two losses by aggregating the 5-arcmin product back
to the parent 0.5-degree grid and comparing cell by cell.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import xarray as xr

SECONDS = None  # placeholder to keep imports tidy


def parent_sum(field_5min: np.ndarray, factor: int = 6) -> np.ndarray:
    """Aggregate a 5-arcmin field to its 0.5-degree parent cells by summation."""
    ny, nx = field_5min.shape
    return field_5min.reshape(ny // factor, factor, nx // factor, factor).sum(axis=(1, 3))


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--sector", choices=["domestic", "industrial"], default="domestic")
    p.add_argument("--years", type=int, nargs="+", default=[1980, 1990, 2000, 2010, 2014])
    p.add_argument("--domain", type=Path,
                   default=Path("/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_domain_nogl.nc"))
    p.add_argument("--legacy-root", type=Path,
                   default=Path("/lustre/backup/WUR/ESG/marin052/waterUseForcing/historic"),
                   help="root of the legacy historic forcing tree")
    p.add_argument("--out", type=Path, default=Path("qa/water_use/downscaling_conservation.json"))
    args = p.parse_args()

    base = args.legacy_root
    raw_var, raw_file, prod_dir, prod_tpl = {
        "domestic": ("domww", "domww_histsoc_annual_1901_2021.nc", "demand", "domwith_mm_day_{year}.nc"),
        "industrial": ("indww", "indww_histsoc_annual_1901_2021.nc", "demand", "indwith_mm_day_{year}.nc"),
    }[args.sector]

    raw_ds = xr.open_dataset(base / args.sector / "input" / raw_file, decode_times=False)
    raw = raw_ds[raw_var]
    # The ISIMIP source grid runs north->south while the model domain runs
    # south->north; flip so parent and child cells refer to the same latitude.
    raw_descending = float(raw_ds["lat"][0]) > float(raw_ds["lat"][-1])
    dom = xr.open_dataset(args.domain)
    area = dom["area"].values
    active = np.isfinite(dom["mask"].values)

    rows = []
    for year in args.years:
        raw_year = raw.isel(time=year - 1901).values.astype(np.float64)
        if raw_descending:
            raw_year = raw_year[::-1, :]
        raw_year = np.where(np.isfinite(raw_year) & (raw_year < 1e19), raw_year, 0.0)

        prod_path = base / args.sector / "output" / prod_dir / prod_tpl.format(year=year)
        prod = xr.open_dataset(prod_path, decode_times=False)["demand"].values
        prod = prod[0] if prod.ndim == 3 else prod
        prod = np.where(np.isfinite(prod) & (prod != -9999), prod, 0.0)

        # mm/day -> m3/yr per cell
        prod_m3yr = prod * 1e-3 * area * 365.0
        prod_m3yr = np.where(active, prod_m3yr, 0.0)

        # aggregate to the 0.5-degree parent grid; raw is already -56..84
        agg = parent_sum(prod_m3yr)
        if agg.shape != raw_year.shape:
            raise SystemExit(f"parent grid mismatch {agg.shape} vs {raw_year.shape}")

        active_frac = parent_sum(active.astype(np.float64)) / 36.0
        fully_inactive = active_frac == 0.0
        partial = (active_frac > 0) & (active_frac < 1)

        raw_total = raw_year.sum()
        lost_inactive = raw_year[fully_inactive].sum()
        resid = raw_year - agg
        # loss inside parents that do have active children
        lost_partial = resid[active_frac > 0].sum()

        rows.append({
            "sector": args.sector,
            "year": year,
            "raw_total_km3yr": round(raw_total / 1e9, 3),
            "product_total_km3yr": round(agg.sum() / 1e9, 3),
            "total_loss_km3yr": round((raw_total - agg.sum()) / 1e9, 3),
            "total_loss_pct": round(100.0 * (raw_total - agg.sum()) / raw_total, 3),
            "loss_parents_with_no_active_child_km3yr": round(lost_inactive / 1e9, 3),
            "loss_parents_with_no_active_child_pct": round(100.0 * lost_inactive / raw_total, 3),
            "loss_inside_active_parents_km3yr": round(lost_partial / 1e9, 3),
            "loss_inside_active_parents_pct": round(100.0 * lost_partial / raw_total, 3),
            "parents_losing_more_than_1pct": int(
                ((resid > 0.01 * np.maximum(raw_year, 1e-9)) & (active_frac > 0) & (raw_year > 0)).sum()
            ),
            "parents_with_active_children_and_zero_product": int(
                ((agg == 0) & (raw_year > 0) & (active_frac > 0)).sum()
            ),
        })
        print(json.dumps(rows[-1]), flush=True)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    existing = json.loads(args.out.read_text()) if args.out.exists() else []
    existing = [r for r in existing if r.get("sector") != args.sector]
    args.out.write_text(json.dumps(existing + rows, indent=2))
    print(f"-> {args.out}", flush=True)


if __name__ == "__main__":
    main()
