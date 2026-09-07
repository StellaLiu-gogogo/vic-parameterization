#!/usr/bin/env python
"""Rebuild the coupled run's MODFLOW landmask and ibound on the VIC domain.

The coupled plugin reads `landmask_oc.nc` and `ibound_oc.nc` from its static
input directory. Both are inherited from PCR-GLOBWB and carry 2,288,857 active
cells -- 100,306 more than the VIC domain, all of them Greenland -- so MODFLOW
has been solving a larger domain than VIC drives. Owner decision 2026-09-07:
the two must use the same domain.

This script writes new files rather than editing the originals, and builds the
CHD ring with `build_ibound` imported from `mf6_steady_state.py` rather than a
copy of it. That is the point: the coupled run's active domain and coastal
constant-head ring then agree with the steady state that hands it an initial
head, cell for cell, because they come from one implementation.

File conventions are copied from the originals so the plugin needs no code
change, only a path change in `config_module.py`:

  landmask : variable `run_cell`, int32, _FillValue -9999, 1 on active land.
             The plugin tests `np.isnan(landmask)`, so inactive must decode to
             NaN -- which is what the -9999 fill does under mask_and_scale.
  ldd      : variable as in the source, NaN off the domain. The plugin's
             get_drn_param takes a minimum of Z0_floodplain per subcatchment id
             (`np.unique(ldd)[:-1]`), and an id that survives in the file but
             has no cell left under the smaller mask reduces an empty array:
             `ValueError: zero-size array to reduction operation minimum`.
             1,422 of the 21,807 ids are Greenland-only. Masking the ldd to the
             domain removes them from `np.unique` and the reduction is safe.
             (That whole BASE_S3 branch is dead -- audit section 2.7 shows it
             collapses to Z0_floodplain -- but it still has to not crash.)
  ibound   : variable `ibound`, float64, _FillValue NaN,
             1 = active land, 2 = coastal CHD ring, 0 = inactive.
             `get_chd_input()` puts head 0 on every `ibound == 2` cell in both
             layers, the same convention as the steady state's SEA_LEVEL.

Usage example:
    python build_coupled_domain_inputs.py \
        --domain /path/vic_global_5min_domain_nogl.nc \
        --reference-dir /path/vic_coupled/Data/MODFLOW/static/global \
        --outdir /path/vic_coupled/Data/MODFLOW/static/global \
        --suffix _nogl
"""

import argparse
import importlib.util
import json
import os
import sys
from datetime import datetime, timezone

import numpy as np
import xarray as xr

HERE = os.path.dirname(os.path.abspath(__file__))


def load_steady_state_module():
    """Import mf6_steady_state so build_ibound has exactly one implementation."""
    path = os.path.join(HERE, 'mf6_steady_state.py')
    spec = importlib.util.spec_from_file_location('mf6_steady_state', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def parse_args():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--domain', required=True, help='VIC domain NetCDF (mask)')
    p.add_argument('--reference-dir', required=True,
                   help='Directory holding the landmask/ibound being replaced')
    p.add_argument('--outdir', required=True)
    p.add_argument('--suffix', default='_nogl',
                   help='Inserted before .nc in the output names')
    p.add_argument('--landmask-name', default='landmask_oc.nc')
    p.add_argument('--ibound-name', default='ibound_oc.nc')
    p.add_argument('--ldd-name', default='ldd_oc.nc')
    p.add_argument('--report', default=None, help='QA JSON path')
    p.add_argument('--overwrite', action='store_true')
    return p.parse_args()


def out_name(name, suffix):
    stem, ext = os.path.splitext(name)
    return stem + suffix + ext


def describe(arr, values):
    return {str(int(v)): int(np.sum(arr == v)) for v in values}


def main():
    args = parse_args()
    ss = load_steady_state_module()
    os.makedirs(args.outdir, exist_ok=True)

    dom = xr.open_dataset(args.domain)
    lat = dom['lat'].values
    lon = dom['lon'].values
    mask = dom['mask'].values
    land = np.nan_to_num(mask) == 1
    if not np.all(np.diff(lat) > 0):
        sys.exit('ERROR: domain latitude is not ascending.')

    ref_lm = xr.open_dataset(os.path.join(args.reference_dir, args.landmask_name),
                             mask_and_scale=False)
    ref_ib = xr.open_dataset(os.path.join(args.reference_dir, args.ibound_name),
                             mask_and_scale=False)
    for name, ds in ((args.landmask_name, ref_lm), (args.ibound_name, ref_ib)):
        if not np.allclose(ds['lat'].values, lat, atol=1e-6) or \
           not np.allclose(ds['lon'].values, lon, atol=1e-6):
            sys.exit('ERROR: %s is not on the domain grid.' % name)

    ibound = ss.build_ibound(mask)          # 1 land, 2 CHD ring, 0 inactive
    n_land = int((ibound == 1).sum())
    n_chd = int((ibound == 2).sum())
    if n_land != int(land.sum()):
        sys.exit('ERROR: build_ibound produced %d land cells, domain has %d'
                 % (n_land, int(land.sum())))

    run_cell = np.where(land, np.int32(1), np.int32(-9999))
    lm = xr.Dataset({'run_cell': (('lat', 'lon'), run_cell)},
                    coords={'lat': lat, 'lon': lon})
    lm['run_cell'].attrs = {'units': 'flag',
                            'long_name': 'flag of the cell is running'}
    ib = xr.Dataset({'ibound': (('lat', 'lon'), ibound.astype(np.float64))},
                    coords={'lat': lat, 'lon': lon})

    provenance = {
        'created': datetime.now(timezone.utc).isoformat(),
        'created_by': os.path.basename(__file__),
        'source_domain': args.domain,
        'replaces': os.path.join(args.reference_dir, args.landmask_name) + ' / '
                    + os.path.join(args.reference_dir, args.ibound_name),
        'note': ('Rebuilt on the VIC active domain so MODFLOW and VIC solve the '
                 'same cells. CHD ring from build_ibound() of mf6_steady_state.py, '
                 'width %d cells.' % ss.CHD_RING_WIDTH),
    }
    lm.attrs = dict(provenance)
    ib.attrs = dict(provenance)

    ref_ldd = xr.open_dataarray(os.path.join(args.reference_dir, args.ldd_name))
    ldd_v = ref_ldd.values.astype(np.float32)
    ldd_new = np.where(land, ldd_v, np.nan).astype(np.float32)
    ld = xr.Dataset({'ldd': (('lat', 'lon'), ldd_new)}, coords={'lat': lat, 'lon': lon})
    ld['ldd'].attrs = dict(ref_ldd.attrs)

    ld.attrs = dict(provenance)
    paths = {}
    for ds, name, enc in (
            (lm, out_name(args.landmask_name, args.suffix),
             {'run_cell': {'dtype': 'int32', '_FillValue': -9999,
                           'zlib': True, 'complevel': 4}}),
            (ib, out_name(args.ibound_name, args.suffix),
             {'ibound': {'dtype': 'float64', '_FillValue': np.nan,
                         'zlib': True, 'complevel': 4}}),
            (ld, out_name(args.ldd_name, args.suffix),
             {'ldd': {'dtype': 'float32', '_FillValue': np.float32(np.nan),
                      'zlib': True, 'complevel': 4}})):
        path = os.path.join(args.outdir, name)
        if os.path.exists(path) and not args.overwrite:
            sys.exit('ERROR: %s exists (use --overwrite).' % path)
        ds.to_netcdf(path, encoding=enc)
        paths[name] = path
        print('written ->', path, flush=True)

    # ---- verification, read back from disk the way the plugin reads it ----
    lm_back = xr.open_dataarray(paths[out_name(args.landmask_name, args.suffix)])
    ib_back = xr.open_dataarray(paths[out_name(args.ibound_name, args.suffix)],
                                mask_and_scale=False)
    lm_active = ~np.isnan(lm_back.values)          # the plugin's own test
    ref_lm_active = ~np.isnan(
        xr.open_dataarray(os.path.join(args.reference_dir, args.landmask_name)).values)
    ref_ib_v = ref_ib['ibound'].values

    qa = {
        **provenance,
        'grid': {'shape': list(mask.shape),
                 'lat_ascending': bool(np.all(np.diff(lat) > 0)),
                 'lat_matches_domain_bitwise': bool(np.array_equal(lm_back['lat'].values, lat)),
                 'lon_matches_domain_bitwise': bool(np.array_equal(lm_back['lon'].values, lon))},
        'new': {'n_active_landmask': int(lm_active.sum()),
                'ibound_counts': describe(ib_back.values, (0, 1, 2)),
                'landmask_equals_domain': bool(np.array_equal(lm_active, land)),
                'ibound_land_equals_domain': bool(np.array_equal(ib_back.values == 1, land)),
                'chd_disjoint_from_land': bool(not np.any((ib_back.values == 2) & land))},
        'old': {'n_active_landmask': int(ref_lm_active.sum()),
                'ibound_counts': describe(ref_ib_v, (0, 1, 2)),
                'landmask_equals_domain': bool(np.array_equal(ref_lm_active, land))},
    }
    # The reduction that get_drn_param performs, checked here rather than
    # discovered an hour into a run.
    ldd_back = xr.open_dataarray(paths[out_name(args.ldd_name, args.suffix)]).values
    def empty_ids(ldd, valid):
        u = np.unique(ldd)
        u = u[:-1] if u.size and np.isnan(u[-1]) else u
        return [float(x) for x in u if not ((ldd == x) & valid).any()]
    qa['ldd'] = {
        'n_ids_source': int(np.unique(ldd_v)[:-1].size),
        'n_ids_after_masking': int(np.unique(ldd_back)[:-1].size),
        'n_empty_ids_source_under_new_mask': len(empty_ids(ldd_v, land)),
        'n_empty_ids_after_masking': len(empty_ids(ldd_back, land)),
        'n_cells_source': int(np.isfinite(ldd_v).sum()),
        'n_cells_after_masking': int(np.isfinite(ldd_back).sum()),
    }
    qa['change'] = {
        'landmask_cells_removed': int(ref_lm_active.sum() - lm_active.sum()),
        'cells_active_before_now_inactive': int(np.sum(ref_lm_active & ~lm_active)),
        'cells_inactive_before_now_active': int(np.sum(~ref_lm_active & lm_active)),
        'chd_cells_before': int(np.sum(ref_ib_v == 2)),
        'chd_cells_after': int(np.sum(ib_back.values == 2)),
    }
    removed = ref_lm_active & ~lm_active
    if removed.any():
        ii, jj = np.where(removed)
        qa['change']['removed_cells_lat_range'] = [float(lat[ii].min()), float(lat[ii].max())]
        qa['change']['removed_cells_lon_range'] = [float(lon[jj].min()), float(lon[jj].max())]

    ok = (qa['ldd']['n_empty_ids_after_masking'] == 0
          and qa['ldd']['n_cells_after_masking'] == int(land.sum())
          and qa['new']['landmask_equals_domain'] and qa['new']['ibound_land_equals_domain']
          and qa['new']['chd_disjoint_from_land']
          and qa['grid']['lat_matches_domain_bitwise']
          and qa['grid']['lon_matches_domain_bitwise']
          and qa['change']['cells_inactive_before_now_active'] == 0)
    qa['all_checks_passed'] = bool(ok)
    print(json.dumps(qa, indent=2), flush=True)

    report = args.report or os.path.join(args.outdir, 'coupled_domain_rebuild.qa.json')
    with open(report, 'w') as f:
        json.dump(qa, f, indent=2)
    print('QA ->', report, flush=True)
    if not ok:
        sys.exit('ERROR: verification failed; see the report above.')
    print('all checks passed', flush=True)


if __name__ == '__main__':
    main()
