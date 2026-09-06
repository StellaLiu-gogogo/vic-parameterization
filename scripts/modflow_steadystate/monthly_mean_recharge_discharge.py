#!/usr/bin/env python
"""Long-term mean recharge and discharge for the VIC-WUR--MODFLOW 6 workflow.

Builds two of the three REQUIRED hydrological inputs of `mf6_steady_state.py`
from a set of VIC-WUR MONTHLY history files:

  OUT_GWRECHARGE  mm/year : calendar-year SUM of the monthly sums, then the
                            mean over the years in the period.
  OUT_DISCHARGE   m3/s    : plain time mean over every month in the period.

Why the two variables are aggregated differently
------------------------------------------------
VIC writes both with `AGG_TYPE_SUM` / `AGG_TYPE_AVG` semantics that are carried
in their `cell_methods` attribute (`vic_history.c`):

  OUT_GWRECHARGE  units mm, cell_methods "time: sum"  -> mm per month.
      Taking a plain time mean of this would give mm/month, a factor ~12 too
      small for a mm/year input. It must be summed over each calendar year
      first (audit doc section 2.2).
  OUT_DISCHARGE   units m3 s-1, cell_methods "time: mean" -> an intensive rate.
      Its long-term value is a plain mean over the monthly means. This is the
      unweighted mean over months, exactly as in the placeholder product
      (cdo timmean over monthly means); it differs from the day-weighted mean
      by O(0.1 %) because months have unequal length.

OUT_GWRECHARGE vs OUT_RECHARGE
------------------------------
The monthly files carry both. They are NOT interchangeable
(`vic_run/src/runoff.c:709-713`, `put_data.c:654-656`):

  OUT_RECHARGE   = Q12[Nlayer-2], drainage from the middle soil layer into the
                   BOTTOM SOIL LAYER: an internal soil flux.
  OUT_GWRECHARGE = Q12[Nlayer-1], drainage out of the bottom soil layer into
                   the GROUNDWATER AQUIFER. This is the flux that leaves the
                   VIC soil column, and the one VIC's own water balance closes
                   on (`put_data.c:537-538`).

MODFLOW's RCH package needs the flux entering the aquifer, so this script --
like `mf6_steady_state.py` -- uses OUT_GWRECHARGE.

NaN handling is strict on purpose: a year is NaN unless all 12 of its months
are valid, and the multi-year mean is NaN unless every year is valid. A NaN
inside the active VIC domain therefore cannot be hidden by a partial average;
it shows up in the QA report and has to be explained.

Nothing is hard-wired: every path, variable and year comes from the command
line, so the script is reusable for the F (GWM=FALSE) arm and for the
human-impact line.

Usage example:
    python monthly_mean_recharge_discharge.py \
        --monthly-glob '/scratch-shared/sliu/prod/result_p*/prod_p*_monthly.*.nc' \
        --year-start 1979 --year-end 2019 \
        --domain /path/to/vic_global_5min_domain_nogl.nc \
        --source-commit e083c9f3 --gwm-arm TRUE \
        --output /path/to/mean41yr_1979_2019_natpcv_gwm_v1.nc
"""

import argparse
import glob
import json
import os
import sys
from datetime import datetime, timezone

import numpy as np
import xarray as xr

MONTHS_PER_YEAR = 12


def parse_args():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--monthly-glob', required=True,
                   help='Glob pattern for the VIC-WUR monthly history files')
    p.add_argument('--recharge-var', default='OUT_GWRECHARGE',
                   help='Groundwater recharge variable (expects cell_methods "time: sum")')
    p.add_argument('--discharge-var', default='OUT_DISCHARGE',
                   help='Routed discharge variable (expects cell_methods "time: mean")')
    p.add_argument('--year-start', type=int, default=None,
                   help='First calendar year to include (inclusive)')
    p.add_argument('--year-end', type=int, default=None,
                   help='Last calendar year to include (inclusive)')
    p.add_argument('--domain', default=None,
                   help='VIC domain NetCDF (mask/area) used for the QA report only')
    p.add_argument('--output', required=True, help='Output NetCDF path')
    p.add_argument('--qa-report', default=None,
                   help='QA JSON path (default: <output>.qa.json)')
    p.add_argument('--source-commit', default='unknown',
                   help='VIC commit SHA that produced the input files')
    p.add_argument('--gwm-arm', default='unknown',
                   help='Groundwater-module arm of the source run (TRUE/FALSE)')
    p.add_argument('--experiment', default='',
                   help='Free-text label for the source experiment')
    p.add_argument('--overwrite', action='store_true',
                   help='Allow overwriting an existing output file')
    return p.parse_args()


def check_calendar(time_index, y0, y1):
    """Fail unless every year in [y0, y1] has exactly 12 distinct months."""
    years = time_index.year.values
    months = time_index.month.values
    pairs = list(zip(years.tolist(), months.tolist()))
    if len(set(pairs)) != len(pairs):
        dup = sorted({p for p in pairs if pairs.count(p) > 1})
        sys.exit('ERROR: duplicated year-months in the concatenated series: %s' % dup[:20])
    counts = {}
    for y in range(y0, y1 + 1):
        counts[y] = int(np.sum(years == y))
    print('per-year month counts (%d-%d):' % (y0, y1), flush=True)
    for y in range(y0, y1 + 1):
        flag = '' if counts[y] == MONTHS_PER_YEAR else '   <-- NOT 12'
        print('  %d: %2d%s' % (y, counts[y], flag), flush=True)
    bad = {y: c for y, c in counts.items() if c != MONTHS_PER_YEAR}
    if bad:
        sys.exit('ERROR: incomplete calendar years %s; refusing to average.' % bad)
    print('all %d years complete (12 months each)' % (y1 - y0 + 1), flush=True)
    return counts


def field_stats(values, mask):
    """NaN / negative / zero counts inside and outside the active domain."""
    inside = mask == 1
    outside = ~inside
    nan = np.isnan(values)
    with np.errstate(invalid='ignore'):
        neg = values < 0
        zero = values == 0
    return {
        'n_cells_total': int(values.size),
        'n_active_cells': int(inside.sum()),
        'n_nan_in_domain': int((nan & inside).sum()),
        'n_negative_in_domain': int((neg & inside).sum()),
        'n_zero_in_domain': int((zero & inside).sum()),
        'n_nan_outside_domain': int((nan & outside).sum()),
        'n_cells_outside_domain': int(outside.sum()),
        'min_in_domain': float(np.nanmin(np.where(inside, values, np.nan))),
        'max_in_domain': float(np.nanmax(np.where(inside, values, np.nan))),
        'p05_in_domain': float(np.nanpercentile(values[inside], 5)),
        'p50_in_domain': float(np.nanpercentile(values[inside], 50)),
        'p95_in_domain': float(np.nanpercentile(values[inside], 95)),
    }


def main():
    args = parse_args()

    files = sorted(glob.glob(args.monthly_glob))
    if not files:
        sys.exit('ERROR: no monthly files match %r. Refusing to fall back to '
                 'any historical dataset.' % args.monthly_glob)
    if os.path.exists(args.output) and not args.overwrite:
        sys.exit('ERROR: output %s exists (use --overwrite).' % args.output)
    qa_path = args.qa_report or (args.output + '.qa.json')

    print('opening %d monthly files:' % len(files), flush=True)
    for f in files:
        print('  ', f, flush=True)
    ds = xr.open_mfdataset(files, combine='by_coords', parallel=False)

    for v in (args.recharge_var, args.discharge_var):
        if v not in ds:
            sys.exit('ERROR: variable %r not in the monthly files. Available: %s'
                     % (v, sorted(ds.data_vars)))

    rch = ds[args.recharge_var]
    dis = ds[args.discharge_var]

    # Assert the aggregation semantics rather than assuming them.
    rch_cm = rch.attrs.get('cell_methods', '')
    dis_cm = dis.attrs.get('cell_methods', '')
    if 'time: sum' not in rch_cm:
        sys.exit('ERROR: %s has cell_methods %r, expected "time: sum". The '
                 'annual-sum step is only correct for a monthly accumulation.'
                 % (args.recharge_var, rch_cm))
    if 'time: mean' not in dis_cm:
        sys.exit('ERROR: %s has cell_methods %r, expected "time: mean".'
                 % (args.discharge_var, dis_cm))
    if rch.attrs.get('units') != 'mm':
        sys.exit('ERROR: %s units %r, expected "mm".'
                 % (args.recharge_var, rch.attrs.get('units')))
    if dis.attrs.get('units') != 'm3 s-1':
        sys.exit('ERROR: %s units %r, expected "m3 s-1".'
                 % (args.discharge_var, dis.attrs.get('units')))

    y0 = args.year_start if args.year_start is not None else int(ds['time.year'].min())
    y1 = args.year_end if args.year_end is not None else int(ds['time.year'].max())
    rch = rch.sel(time=slice('%d-01-01' % y0, '%d-12-31' % y1))
    dis = dis.sel(time=slice('%d-01-01' % y0, '%d-12-31' % y1))
    print('period %d-%d, %d monthly steps' % (y0, y1, rch.sizes['time']), flush=True)
    check_calendar(rch.indexes['time'], y0, y1)

    lat = ds['lat'].values
    if not np.all(np.diff(lat) > 0):
        sys.exit('ERROR: latitude is not ascending in the source files.')

    # --- recharge: calendar-year sum, then mean over years -----------------
    # min_count=12 -> a year with any missing month is NaN, not a short sum.
    print('computing annual recharge sums ...', flush=True)
    annual = rch.groupby('time.year').sum('time', min_count=MONTHS_PER_YEAR)
    # skipna=False -> a single NaN year makes the cell NaN, it is not hidden.
    rch_mean = annual.mean('year', skipna=False).compute()

    print('computing mean discharge ...', flush=True)
    dis_mean = dis.mean('time', skipna=False).compute()

    # --- QA ----------------------------------------------------------------
    rv = rch_mean.values.astype(np.float64)
    dv = dis_mean.values.astype(np.float64)
    if args.domain:
        dom = xr.open_dataset(args.domain)
        if not np.allclose(dom['lat'].values, lat, atol=1e-3):
            sys.exit('ERROR: domain latitude does not match the source grid.')
        mask = np.where(np.isnan(dom['mask'].values), 0, dom['mask'].values)
        area = dom['area'].values.astype(np.float64)
    else:
        mask = np.ones(rv.shape)
        area = np.ones(rv.shape)
    inside = mask == 1

    aw = np.nansum(np.where(inside, rv * area, 0.0)) / np.nansum(np.where(inside & ~np.isnan(rv), area, 0.0))
    qa = {
        'script': os.path.basename(__file__),
        'created_utc': datetime.now(timezone.utc).isoformat(),
        'monthly_glob': args.monthly_glob,
        'source_files': [os.path.basename(f) for f in files],
        'source_commit': args.source_commit,
        'gwm_arm': args.gwm_arm,
        'experiment': args.experiment,
        'period': '%d-%d' % (y0, y1),
        'n_years': y1 - y0 + 1,
        'n_months': int(rch.sizes['time']),
        'domain': args.domain,
        'recharge': {
            'variable': args.recharge_var,
            'units': 'mm/year (calendar-year sum of monthly sums, mean over years)',
            'area_weighted_mean_mm_yr': float(aw),
            **field_stats(rv, mask),
        },
        'discharge': {
            'variable': args.discharge_var,
            'units': 'm3 s-1 (unweighted mean over all months)',
            **field_stats(dv, mask),
        },
    }
    print(json.dumps(qa, indent=2), flush=True)
    with open(qa_path, 'w') as f:
        json.dump(qa, f, indent=2)

    # --- export -------------------------------------------------------------
    # Variable names, units and description follow the placeholder product
    # (mean30year_1979_2010_vicwur5min.nc) so mf6_steady_state.py needs only a
    # path change. A length-1 time dimension is kept for the same reason; the
    # steady-state script squeezes it away.
    tmid = np.datetime64('%d-01-01' % y0) + (np.datetime64('%d-01-01' % (y1 + 1))
                                             - np.datetime64('%d-01-01' % y0)) / 2
    out = xr.Dataset(
        {
            args.recharge_var: (('time', 'lat', 'lon'), rv[None].astype(np.float32)),
            args.discharge_var: (('time', 'lat', 'lon'), dv[None].astype(np.float32)),
        },
        coords={'time': [tmid], 'lat': lat, 'lon': ds['lon'].values},
    )
    out[args.recharge_var].attrs = {
        'standard_name': rch.attrs.get('standard_name', 'subsurfaceflux'),
        'long_name': rch.attrs.get('long_name', 'GWrecharge'),
        'units': 'mm',
        'cell_methods': 'time: sum within years time: mean over years',
        'description': rch.attrs.get('description',
                                     'recharge to the groundwater aquifer Q12[2]'),
        'aggregation': ('calendar-year sum of the monthly sums, then the mean '
                        'over the %d years; interpret as mm/year' % (y1 - y0 + 1)),
    }
    out[args.discharge_var].attrs = {
        'standard_name': dis.attrs.get('standard_name', 'discharge'),
        'long_name': dis.attrs.get('long_name', 'discharge'),
        'units': 'm3 s-1',
        'cell_methods': 'time: mean',
        'description': dis.attrs.get('description', 'discharge at the cell outflow point'),
        'aggregation': 'unweighted mean over the %d monthly means' % int(rch.sizes['time']),
    }
    out['lat'].attrs = {'units': 'degrees_north', 'long_name': 'latitude',
                        'standard_name': 'latitude', 'axis': 'Y'}
    out['lon'].attrs = {'units': 'degrees_east', 'long_name': 'longitude',
                        'standard_name': 'longitude', 'axis': 'X'}
    out.attrs = {
        'title': 'VIC-WUR long-term mean groundwater recharge and routed discharge',
        'summary': ('MODFLOW 6 steady-state hydrological inputs RECHARGE_INPUT and '
                    'DISCHARGE_INPUT, built by %s' % os.path.basename(__file__)),
        'Conventions': 'CF-1.6',
        'source': 'VIC Image Driver (VIC-WUR)',
        'source_files': '; '.join(os.path.basename(f) for f in files),
        'source_files_full': '; '.join(files),
        'source_commit': args.source_commit,
        'gwm_arm': args.gwm_arm,
        'experiment': args.experiment,
        'period': '%d-%d' % (y0, y1),
        'n_years': y1 - y0 + 1,
        'n_months': int(rch.sizes['time']),
        'created': datetime.now(timezone.utc).isoformat(),
        'created_by': os.path.basename(__file__),
    }
    enc = {v: {'zlib': True, 'complevel': 4, '_FillValue': np.float32(9.96921e+36)}
           for v in (args.recharge_var, args.discharge_var)}
    out.to_netcdf(args.output, encoding=enc)
    print('product written to %s' % args.output, flush=True)
    print('QA report written to %s' % qa_path, flush=True)


if __name__ == '__main__':
    main()
