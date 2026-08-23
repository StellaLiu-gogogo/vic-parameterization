#!/usr/bin/env python
"""Bankfull discharge preprocessing for the VIC-WUR--MODFLOW 6 workflow.

Computes the 1.5-year return-period discharge (Q1.5, "bankfull discharge")
from a multi-year DAILY routed-discharge time series produced by a VIC-WUR
natural-condition simulation.

Method (audited and confirmed 2026-08-22, see
docs/MODFLOW_SteadyState_历史审计与重构方案_20260822.md):
  1. Annual maxima series (AMS): per calendar year, the maximum of the daily
     discharge in each grid cell.
  2. Empirical Weibull plotting position on the sorted AMS:
     return period RP_i = (n + 1) / rank_i.
  3. Linear interpolation of the sorted AMS at RP = 1.5.
Cells with fewer than --min-years valid annual maxima return NaN.

This reproduces the statistics of the accepted historical implementation
(06Bankfull_discharge_calculation_daily) while adding explicit QA
diagnostics and provenance metadata. No distribution fitting is used: with
>= 30 years of data, RP = 1.5 lies well inside the empirical distribution.

Inputs are NEVER silently substituted: if the discharge files are missing
the script fails immediately.

Usage example:
    python bankfull_preprocessing.py \
        --discharge-glob '/path/to/daily/nat_g_r_daily_*.nc' \
        --var OUT_DISCHARGE \
        --output /path/to/bankfull_discharge_daily.nc
"""

import argparse
import glob
import json
import os
import sys
from datetime import datetime, timezone

import numpy as np
import xarray as xr


RETURN_PERIOD_YEARS = 1.5


def calc_qbankfull(qs, min_years):
    """Empirical Weibull Q(RP=1.5) from one cell's annual-maxima vector."""
    qs = qs[~np.isnan(qs)]
    if len(qs) < min_years:
        return np.nan
    qs_sorted = np.sort(qs)
    ranks = np.arange(1, len(qs_sorted) + 1)
    rp = (len(qs_sorted) + 1) / ranks  # Weibull plotting position, descending in rank
    # rp is decreasing with rank; reverse both so np.interp sees ascending x
    return np.interp(RETURN_PERIOD_YEARS, rp[::-1], qs_sorted[::-1])


def parse_args():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--discharge-glob', required=True,
                   help='Glob pattern for the daily routed-discharge NetCDF files')
    p.add_argument('--var', default='OUT_DISCHARGE',
                   help='Discharge variable name (m3/s expected)')
    p.add_argument('--output', required=True,
                   help='Output NetCDF path for the bankfull product')
    p.add_argument('--qa-report', default=None,
                   help='Path for the QA JSON report (default: <output>.qa.json)')
    p.add_argument('--min-years', type=int, default=10,
                   help='Minimum number of valid annual maxima per cell')
    p.add_argument('--year-start', type=int, default=None,
                   help='Optional first year to include (inclusive)')
    p.add_argument('--year-end', type=int, default=None,
                   help='Optional last year to include (inclusive)')
    p.add_argument('--workers', type=int, default=8,
                   help='Dask workers (threads_per_worker=1)')
    p.add_argument('--memory-limit', default='6GB',
                   help='Per-worker dask memory limit')
    p.add_argument('--overwrite', action='store_true',
                   help='Allow overwriting an existing output file')
    return p.parse_args()


def main():
    args = parse_args()

    files = sorted(glob.glob(args.discharge_glob))
    if not files:
        sys.exit(f'ERROR: no discharge files match {args.discharge_glob!r}. '
                 'Refusing to fall back to any historical dataset.')
    if os.path.exists(args.output) and not args.overwrite:
        sys.exit(f'ERROR: output {args.output} exists (use --overwrite).')

    qa_path = args.qa_report or (args.output + '.qa.json')

    from dask.distributed import Client
    client = Client(n_workers=args.workers, threads_per_worker=1,
                    memory_limit=args.memory_limit)
    print(f'dask client: {client}', flush=True)

    print(f'opening {len(files)} files ...', flush=True)
    ds = xr.open_mfdataset(files, combine='by_coords', parallel=True)
    if args.var not in ds:
        sys.exit(f'ERROR: variable {args.var!r} not found in the discharge files. '
                 f'Available: {list(ds.data_vars)}')
    q = ds[args.var]

    if args.year_start is not None or args.year_end is not None:
        y0 = args.year_start or int(q['time.year'].min())
        y1 = args.year_end or int(q['time.year'].max())
        q = q.sel(time=slice(f'{y0}-01-01', f'{y1}-12-31'))
    years = np.unique(q['time.year'].values)
    print(f'time coverage: {years.min()}-{years.max()} ({len(years)} years)', flush=True)

    # Annual maxima series over calendar years
    annual_max = q.resample(time='YE').max()
    annual_max = annual_max.chunk({'lat': 120, 'lon': 120, 'time': -1})

    bankfull = xr.apply_ufunc(
        calc_qbankfull, annual_max,
        input_core_dims=[['time']],
        kwargs={'min_years': args.min_years},
        vectorize=True, dask='parallelized', output_dtypes=[float])

    # Long-term mean of the same series, for the Qbank >= Qmean QA check
    qmean = q.mean(dim='time')

    print('computing bankfull ...', flush=True)
    bankfull = bankfull.compute()
    print('computing mean discharge (QA) ...', flush=True)
    qmean = qmean.compute()

    # ---------------- QA diagnostics ----------------
    qb = bankfull.values
    qm = qmean.values
    valid = ~np.isnan(qb)
    both = valid & ~np.isnan(qm)
    with np.errstate(invalid='ignore', divide='ignore'):
        below = both & (qb < qm)
        ratio = np.where(both & (qm > 0.01), qb / np.where(qm > 0.01, qm, np.nan), np.nan)
    qa = {
        'script': os.path.basename(__file__),
        'created_utc': datetime.now(timezone.utc).isoformat(),
        'discharge_glob': args.discharge_glob,
        'n_files': len(files),
        'years': [int(years.min()), int(years.max())],
        'n_years': int(len(years)),
        'return_period_years': RETURN_PERIOD_YEARS,
        'min_years': args.min_years,
        'n_valid_cells': int(valid.sum()),
        'n_zero_bankfull_cells': int(np.sum(valid & (qb == 0))),
        'n_qbank_below_qmean': int(below.sum()),
        'pct_qbank_below_qmean': float(100.0 * below.sum() / max(both.sum(), 1)),
        'ratio_qbank_qmean_median': float(np.nanmedian(ratio)),
        'ratio_qbank_qmean_p05': float(np.nanpercentile(ratio, 5)),
        'ratio_qbank_qmean_p95': float(np.nanpercentile(ratio, 95)),
        'qbank_max_m3s': float(np.nanmax(qb)),
    }
    print(json.dumps(qa, indent=2), flush=True)
    with open(qa_path, 'w') as f:
        json.dump(qa, f, indent=2)

    # ---------------- Export ----------------
    bankfull.name = 'bankfull_discharge'
    bankfull.attrs.update({
        'long_name': 'Bankfull discharge',
        'units': 'm3 s-1',
        'description': ('1.5-year return-period discharge from calendar-year annual '
                        'maxima of daily routed discharge; empirical Weibull plotting '
                        'position, linear interpolation at RP=1.5'),
        'source_files_glob': args.discharge_glob,
        'source_variable': args.var,
        'source_years': f'{years.min()}-{years.max()}',
        'min_valid_years': args.min_years,
        'created': datetime.now(timezone.utc).isoformat(),
        'created_by': os.path.basename(__file__),
    })
    out = bankfull.to_dataset()
    # Ship the QA companion mean so downstream scripts can re-check consistency
    qmean.name = 'mean_discharge'
    qmean.attrs.update({'long_name': 'Long-term mean discharge over the same period',
                        'units': 'm3 s-1'})
    out['mean_discharge'] = qmean
    enc = {v: {'zlib': True, 'complevel': 4} for v in out.data_vars}
    out.to_netcdf(args.output, encoding=enc)
    print(f'bankfull product written to {args.output}', flush=True)
    print(f'QA report written to {qa_path}', flush=True)


if __name__ == '__main__':
    main()
