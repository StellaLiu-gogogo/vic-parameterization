#!/usr/bin/env python
"""Put the coupled plugin on the same floodplain surfaces as the steady state.

`mf6_steady_state.py` runs with `--surfaces v2`, taking `min_dem` and
`z0_floodplain` from `floodplain_surfaces_v2.nc`, and then clamps both to the
cell's VIC DEM (`load_inputs`, "terrain consistency"). The coupled plugin reads
the legacy PCR-GLOBWB `Z0_floodplain_oc.nc` and `min_dem_oc.nc` and clamps
neither. Measured over the active domain the two disagree by a median of 8-9 m
and up to 2,965 m -- the same disagreement audit section 5b identifies as the
cause of the spurious extreme artesian heads, and the reason the v2 surfaces
were recomputed in the first place.

That matters here because the surfaces set the geometry the coupled MODFLOW
solves on: `z0_floodplain` becomes the drain-style RIV head and the DRN
elevation, `min_dem` the river bed. Leaving them on the legacy product while
the initial head comes from a v2 steady state means the channel receiving that
head is not the channel that produced it.

This writes the v2 surfaces, clamped exactly as the steady state clamps them,
into the one-variable-per-file layout the plugin expects, so they can be
supplied through VIC_MF_Z0_FLOODPLAIN_FILE and VIC_MF_MIN_DEM_FILE without
editing the plugin. The plugin's own later handling -- flooring min_dem at 0
and raising a negative z0 to it -- matches what build_riv does downstream, so
pre-clamping here reproduces the steady state's arrays rather than doubling up.

Usage example:
    python build_coupled_surfaces_v2.py \
        --surfaces /path/surfaces_v2/floodplain_surfaces_v2.nc \
        --dem /path/07mf_input/dem_ini_oc.nc \
        --domain /path/vic_global_5min_domain_nogl.nc \
        --reference-dir /path/static/global \
        --outdir /path/static/global --suffix _v2clamped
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
    p.add_argument('--surfaces', required=True, help='floodplain_surfaces_v2.nc')
    p.add_argument('--dem', required=True, help='The DEM the steady state clamps to')
    p.add_argument('--dem-var', default='elev')
    p.add_argument('--domain', required=True)
    p.add_argument('--reference-dir', required=True,
                   help='Directory holding the legacy surfaces being replaced')
    p.add_argument('--z0-name', default='Z0_floodplain_oc.nc')
    p.add_argument('--min-dem-name', default='min_dem_oc.nc')
    p.add_argument('--outdir', required=True)
    p.add_argument('--suffix', default='_v2clamped')
    p.add_argument('--report', default=None)
    p.add_argument('--overwrite', action='store_true')
    return p.parse_args()


def out_name(name, suffix):
    stem, ext = os.path.splitext(name)
    return stem + suffix + ext


def stats(v, sel):
    x = v[sel & np.isfinite(v)]
    if x.size == 0:
        return None
    return {'n': int(x.size), 'min': float(x.min()), 'p05': float(np.percentile(x, 5)),
            'p50': float(np.percentile(x, 50)), 'p95': float(np.percentile(x, 95)),
            'max': float(x.max())}


def main():
    args = parse_args()
    os.makedirs(args.outdir, exist_ok=True)

    dom = xr.open_dataset(args.domain)
    lat, lon = dom['lat'].values, dom['lon'].values
    land = np.nan_to_num(dom['mask'].values) == 1

    surf = xr.open_dataset(args.surfaces)
    dem = xr.open_dataset(args.dem)[args.dem_var].values.astype(np.float64)
    for name, a in (('surfaces', surf['lat'].values),):
        if not np.allclose(a, lat, atol=1e-3):
            sys.exit('ERROR: %s is not on the domain grid.' % name)

    out_paths, qa_fields = {}, {}
    for key, src_var, ref_name in (('z0_floodplain', 'z0_floodplain', args.z0_name),
                                   ('min_dem', 'min_dem', args.min_dem_name)):
        v2 = surf[src_var].values.astype(np.float64)
        # the steady state's terrain-consistency clamp, verbatim
        fixable = ~np.isnan(v2) & ~np.isnan(dem)
        n_clamped = int(np.sum(fixable & (v2 > dem)))
        clamped = np.where(fixable, np.minimum(v2, dem), v2)

        ref = xr.open_dataset(os.path.join(args.reference_dir, ref_name), mask_and_scale=False)
        ref_var = [x for x in ref.data_vars if ref[x].ndim >= 2][0]
        ref_v = ref[ref_var].values.astype(np.float64)

        ds = xr.Dataset({ref_var: (('lat', 'lon'), clamped.astype(np.float32))},
                        coords={'lat': lat, 'lon': lon})
        ds[ref_var].attrs = {k: v for k, v in ref[ref_var].attrs.items() if k != '_FillValue'}
        ds.attrs = {
            'description': ('v2 floodplain surface, clamped to the VIC DEM exactly as '
                            'mf6_steady_state.load_inputs clamps it, in the layout the '
                            'coupled plugin reads'),
            'source_surfaces': args.surfaces, 'source_variable': src_var,
            'clamped_to': args.dem, 'replaces': os.path.join(args.reference_dir, ref_name),
            'n_cells_clamped': n_clamped,
            'created': datetime.now(timezone.utc).isoformat(),
            'created_by': os.path.basename(__file__),
        }
        path = os.path.join(args.outdir, out_name(ref_name, args.suffix))
        if os.path.exists(path) and not args.overwrite:
            sys.exit('ERROR: %s exists (use --overwrite).' % path)
        ds.to_netcdf(path, encoding={ref_var: {'dtype': 'float32',
                                               '_FillValue': np.float32(np.nan),
                                               'zlib': True, 'complevel': 4}})
        out_paths[key] = path
        print('written ->', path, flush=True)

        back = xr.open_dataarray(path).values.astype(np.float64)   # the plugin's own call
        d = back - ref_v
        ok = land & np.isfinite(back) & np.isfinite(ref_v)
        qa_fields[key] = {
            'output': path, 'variable': ref_var,
            'n_cells_clamped_to_dem': n_clamped,
            'n_finite_in_domain': int(np.sum(np.isfinite(back) & land)),
            'n_active_domain': int(land.sum()),
            'new': stats(back, land), 'legacy': stats(ref_v, land),
            'diff_vs_legacy_p50': float(np.nanpercentile(np.abs(d[ok]), 50)),
            'diff_vs_legacy_p95': float(np.nanpercentile(np.abs(d[ok]), 95)),
            'diff_vs_legacy_max': float(np.nanmax(np.abs(d[ok]))),
            'matches_steady_state_array': bool(
                np.allclose(back[land], clamped[land], equal_nan=True)),
        }

    qa = {'created': datetime.now(timezone.utc).isoformat(),
          'created_by': os.path.basename(__file__),
          'surfaces': args.surfaces, 'dem': args.dem, 'domain': args.domain,
          'fields': qa_fields}
    ok = all(f['matches_steady_state_array'] and
             f['n_finite_in_domain'] == f['n_active_domain'] for f in qa_fields.values())
    qa['all_checks_passed'] = bool(ok)
    print(json.dumps(qa, indent=2), flush=True)
    report = args.report or os.path.join(args.outdir, 'coupled_surfaces_v2.qa.json')
    with open(report, 'w') as f:
        json.dump(qa, f, indent=2)
    print('QA ->', report, flush=True)
    if not ok:
        sys.exit('ERROR: verification failed.')
    print('all checks passed', flush=True)


if __name__ == '__main__':
    main()
