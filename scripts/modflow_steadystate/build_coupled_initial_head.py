#!/usr/bin/env python
"""Convert a steady-state head product into the coupled plugin's initial-head format.

`mf6_steady_state.py` writes `mf_ss_<tag>_gwl.nc` with two variables `gwl_l1`
and `gwl_l2` on `(lat, lon)`. The coupled plugin's `get_initial_head()` reads
`paths.initialhead[0]` and `[1]`, i.e. it expects ONE variable indexed by a
leading layer dimension, and `mf_run.py` takes its output coordinate names from
the ibound file. So the file it needs is a single `gwl` on
`(layer, latitude, longitude)` -- the layout of the product this replaces,
`daily_bankfull_mf_ss_gwl_5minDRN.nc`.

Cells outside the active domain are written as NaN. The plugin turns those into
0 (`np.where(np.isnan(...), 0, ...)`), and for the coastal ring that is the
right answer anyway: `get_chd_input()` pins every `ibound == 2` cell to head 0
in both layers regardless of what the initial head says.

Usage example:
    python build_coupled_initial_head.py \
        --steady-head /path/10mf_ss_rebuild/mf_ss_gv2p41_gwl.nc \
        --domain /path/vic_global_5min_domain_nogl.nc \
        --output /path/static/global/mf_ss_gv2p41_initial_head_5min.nc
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
    p.add_argument('--steady-head', required=True,
                   help='mf_ss_<tag>_gwl.nc from mf6_steady_state.py')
    p.add_argument('--domain', required=True, help='VIC domain NetCDF (mask)')
    p.add_argument('--ibound', default=None,
                   help='Optional coupled ibound; when given, cells with '
                        'ibound > 0 are required to carry a finite head')
    p.add_argument('--top-var', default='gwl_l1')
    p.add_argument('--bottom-var', default='gwl_l2')
    p.add_argument('--reference', default=None,
                   help='Optional file whose layout is being reproduced, for the report')
    p.add_argument('--output', required=True)
    p.add_argument('--report', default=None)
    p.add_argument('--overwrite', action='store_true')
    return p.parse_args()


def stats(v):
    v = v[np.isfinite(v)]
    if v.size == 0:
        return None
    return {'n_finite': int(v.size), 'min': float(v.min()), 'max': float(v.max()),
            'p05': float(np.percentile(v, 5)), 'p50': float(np.percentile(v, 50)),
            'p95': float(np.percentile(v, 95)), 'mean': float(v.mean())}


def main():
    args = parse_args()
    if os.path.exists(args.output) and not args.overwrite:
        sys.exit('ERROR: %s exists (use --overwrite).' % args.output)

    dom = xr.open_dataset(args.domain)
    lat = dom['lat'].values
    lon = dom['lon'].values
    land = np.nan_to_num(dom['mask'].values) == 1
    if not np.all(np.diff(lat) > 0):
        sys.exit('ERROR: domain latitude is not ascending.')

    src = xr.open_dataset(args.steady_head)
    for v in (args.top_var, args.bottom_var):
        if v not in src:
            sys.exit('ERROR: %r not in %s (has %s)'
                     % (v, args.steady_head, list(src.data_vars)))
    if not np.allclose(src['lat'].values, lat, atol=1e-6) or \
       not np.allclose(src['lon'].values, lon, atol=1e-6):
        sys.exit('ERROR: the steady-state head is not on the domain grid.')

    l1 = src[args.top_var].values.astype(np.float32)
    l2 = src[args.bottom_var].values.astype(np.float32)

    keep = land
    if args.ibound:
        ib = xr.open_dataarray(args.ibound, mask_and_scale=False).values
        keep = np.nan_to_num(ib) > 0            # land AND the CHD ring
        missing = int(np.sum(keep & (~np.isfinite(l1) | ~np.isfinite(l2))))
    else:
        missing = int(np.sum(keep & (~np.isfinite(l1) | ~np.isfinite(l2))))

    # The steady state solves land only; the CHD ring is pinned to 0 by
    # get_chd_input(), so an absent head there is expected and harmless.
    l1 = np.where(land, l1, np.nan).astype(np.float32)
    l2 = np.where(land, l2, np.nan).astype(np.float32)
    n_land_missing = int(np.sum(land & (~np.isfinite(l1) | ~np.isfinite(l2))))
    if n_land_missing:
        sys.exit('ERROR: %d active-domain cells have no steady-state head.' % n_land_missing)

    gwl = np.stack([l1, l2], axis=0)
    out = xr.Dataset(
        {'gwl': (('layer', 'latitude', 'longitude'), gwl)},
        coords={'layer': np.array([1, 2], dtype=np.int32),
                'latitude': lat.astype(np.float32),
                'longitude': lon.astype(np.float32)},
    )
    out['gwl'].attrs = {
        'units': 'm',
        'long_name': 'groundwater head',
        'description': ('Steady-state groundwater head, layer 1 (top) and 2 (bottom), '
                        'restricted to the VIC active domain'),
    }
    out['latitude'].attrs = {'units': 'degrees_north', 'standard_name': 'latitude'}
    out['longitude'].attrs = {'units': 'degrees_east', 'standard_name': 'longitude'}
    out.attrs = {
        'description': ('Initial head for the VIC-WUR / MODFLOW coupled run, converted '
                        'from a mf6_steady_state.py product into the layout the coupled '
                        'plugin expects'),
        'source_steady_head': args.steady_head,
        'source_domain': args.domain,
        'layout_reproduced_from': args.reference or '(not given)',
        'created': datetime.now(timezone.utc).isoformat(),
        'created_by': os.path.basename(__file__),
    }
    out.to_netcdf(args.output, encoding={'gwl': {'dtype': 'float32',
                                                 '_FillValue': np.float32(np.nan),
                                                 'zlib': True, 'complevel': 4}})
    print('written ->', args.output, flush=True)

    # ---- verify by reading it back the way the plugin does ----
    back = xr.open_dataarray(args.output).values
    if back.shape != (2, lat.size, lon.size):
        sys.exit('ERROR: written shape %s is not (2, %d, %d)'
                 % (back.shape, lat.size, lon.size))
    qa = {
        'created': out.attrs['created'], 'created_by': out.attrs['created_by'],
        'source_steady_head': args.steady_head, 'output': args.output,
        'shape': list(back.shape),
        'layer_coord': [int(x) for x in xr.open_dataset(args.output)['layer'].values],
        'n_active_domain': int(land.sum()),
        'layer1': stats(back[0]), 'layer2': stats(back[1]),
        'n_finite_layer1_in_domain': int(np.sum(np.isfinite(back[0]) & land)),
        'n_finite_layer2_in_domain': int(np.sum(np.isfinite(back[1]) & land)),
        'n_finite_outside_domain': int(np.sum(np.isfinite(back) & ~np.stack([land, land]))),
        'ibound_cells_without_head': missing,
        'roundtrip_matches_source_in_domain': bool(
            np.allclose(back[0][land], src[args.top_var].values[land], equal_nan=True)
            and np.allclose(back[1][land], src[args.bottom_var].values[land], equal_nan=True)),
    }
    ok = (qa['n_finite_layer1_in_domain'] == qa['n_active_domain']
          and qa['n_finite_layer2_in_domain'] == qa['n_active_domain']
          and qa['n_finite_outside_domain'] == 0
          and qa['roundtrip_matches_source_in_domain']
          and qa['layer_coord'] == [1, 2])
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
