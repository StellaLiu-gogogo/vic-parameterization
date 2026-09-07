#!/usr/bin/env python
"""Extract a single-variable bankfull discharge file for the coupled plugin.

`bankfull_preprocessing.py` ships two variables, `bankfull_discharge` and the
companion `mean_discharge`. The coupled plugin loads qbank with
`xr.open_dataarray()`, which refuses a file holding more than one data
variable, so the product cannot be handed to it as it stands:

    ValueError: Given file dataset contains more than one data variable.

This writes the bankfull variable alone, in the layout of the file it replaces
(`bankfull_discharge_1979_2010_vicwur5min.nc`): one float64 `bankfull_discharge`
on `(lat, lon)` with a NaN fill.

qbank drives the river geometry of the coupled MODFLOW exactly as it drives the
steady state's -- `config_module.py:463` uses `riv_width = 4.8*sqrt(qbank)` and
`:470` the same Manning depth as `mf6_steady_state.build_riv` -- so the two must
be fed the same product or the channel that receives the initial head is not
the channel that produced it.

Usage example:
    python build_coupled_qbank.py \
        --bankfull /path/bankfull_discharge_daily_1979_2019_natpcv_gwm_v1.nc \
        --domain /path/vic_global_5min_domain_nogl.nc \
        --output /path/static/global/qbank_daily_1979_2019_natpcv_gwm_v1.nc
"""

import argparse
import json
import os
import sys
from datetime import datetime, timezone

import numpy as np
import xarray as xr


def parse_args():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--bankfull', required=True)
    p.add_argument('--domain', required=True)
    p.add_argument('--var', default='bankfull_discharge')
    p.add_argument('--reference', default=None,
                   help='The file being replaced, compared in the report')
    p.add_argument('--output', required=True)
    p.add_argument('--report', default=None)
    p.add_argument('--overwrite', action='store_true')
    return p.parse_args()


def stats(v):
    v = v[np.isfinite(v)]
    return {'n': int(v.size), 'min': float(v.min()), 'p05': float(np.percentile(v, 5)),
            'p50': float(np.percentile(v, 50)), 'p95': float(np.percentile(v, 95)),
            'max': float(v.max())}


def main():
    args = parse_args()
    if os.path.exists(args.output) and not args.overwrite:
        sys.exit('ERROR: %s exists (use --overwrite).' % args.output)

    dom = xr.open_dataset(args.domain)
    lat, lon = dom['lat'].values, dom['lon'].values
    land = np.nan_to_num(dom['mask'].values) == 1

    src = xr.open_dataset(args.bankfull)
    if args.var not in src:
        sys.exit('ERROR: %r not in %s (has %s)' % (args.var, args.bankfull, list(src.data_vars)))
    da = src[args.var].squeeze(drop=True)
    if not np.allclose(da['lat'].values, lat, atol=1e-6) or \
       not np.allclose(da['lon'].values, lon, atol=1e-6):
        sys.exit('ERROR: the bankfull product is not on the domain grid.')
    v = da.values.astype(np.float64)
    n_missing = int(np.sum(land & ~np.isfinite(v)))
    if n_missing:
        sys.exit('ERROR: %d active-domain cells have no bankfull value.' % n_missing)

    out = xr.Dataset({'bankfull_discharge': (('lat', 'lon'), v)},
                     coords={'lat': lat, 'lon': lon})
    out['bankfull_discharge'].attrs = {
        'long_name': 'Bankfull discharge', 'units': 'm3 s-1',
        'description': da.attrs.get(
            'description', 'Bankfull discharge Q(RP=1.5) from daily annual maxima'),
    }
    out.attrs = {
        'description': 'Single-variable bankfull discharge for the VIC-MODFLOW coupled plugin',
        'source_product': args.bankfull, 'source_variable': args.var,
        'source_years': da.attrs.get('source_years', ''),
        'replaces': args.reference or '(not given)',
        'created': datetime.now(timezone.utc).isoformat(),
        'created_by': os.path.basename(__file__),
    }
    out.to_netcdf(args.output, encoding={'bankfull_discharge': {
        'dtype': 'float64', '_FillValue': np.nan, 'zlib': True, 'complevel': 4}})
    print('written ->', args.output, flush=True)

    back = xr.open_dataarray(args.output)           # the plugin's own call
    qa = {'created': out.attrs['created'], 'created_by': out.attrs['created_by'],
          'output': args.output, 'source_product': args.bankfull,
          'open_dataarray_works': True,
          'shape': list(back.shape),
          'n_active_domain': int(land.sum()),
          'n_finite_in_domain': int(np.sum(np.isfinite(back.values) & land)),
          'new': stats(back.values[land])}
    if args.reference and os.path.exists(args.reference):
        r = xr.open_dataarray(args.reference).values
        qa['old'] = stats(r[land])
        qa['median_ratio_new_over_old'] = float(qa['new']['p50'] / qa['old']['p50'])
        qa['implied_river_width_ratio'] = float(np.sqrt(qa['median_ratio_new_over_old']))
    ok = (qa['n_finite_in_domain'] == qa['n_active_domain']
          and qa['shape'] == [lat.size, lon.size])
    qa['all_checks_passed'] = bool(ok)
    print(json.dumps(qa, indent=2), flush=True)
    report = args.report or (args.output + '.qa.json')
    with open(report, 'w') as f:
        json.dump(qa, f, indent=2)
    print('QA ->', report, flush=True)
    if not ok:
        sys.exit('ERROR: verification failed.')
    print('all checks passed', flush=True)


if __name__ == '__main__':
    main()
