#!/usr/bin/env python
"""Build the capillary-rise (FOC) parameter file the coupled plugin reads.

The plugin reads ONE file for the fully coupled (FOC) path
(`config_module.py`: `mf_static_filenames['capillary']`, overridable through
`VIC_MF_CAPILLARY_FILE`):

  * `get_cpr_param()`   -> `cpsurface`, `cprate`, `cpdistinct`  (MODFLOW EVT package)
  * `update_statefile()` -> `max_moist[nlayer]`                 (saturation cap when
                            the EVT water is written into STATE_SOIL_MOISTURE)

Two of those four fields are geometry/capacity of the VIC soil column and must
come from the soil bundle the run actually uses; the other two are the owner's
capillary-rise parameters. The owner's files (thesis parameterisation,
`caprise_param/02_mfEVTinput/`) carry `cpsurface` and `max_moist` derived from
the superseded 2025 parameter file (layer-2 depth 5 m against 0.5-4 m in the
soil-v10 bundle, so `max_moist` layer 2 is ~1,100 mm too high and `cpsurface`
sits ~2.5 m below the real bottom of the column), and they zero `max_moist`
wherever the capillary mask is off. `update_statefile` compares every domain
cell against `max_moist`, so a zero there reads as "saturated" and empties the
column upward every month. Neither can be used as delivered.

This script therefore takes `cprate` and `cpdistinct` verbatim from the
owner's file, recomputes `cpsurface = elev - sum(depth)` and
`max_moist = depth * (1 - bulk_density/soil_density) * 1000` (VIC's own
definition) from the bundle on every domain cell, restricts everything to the
VIC domain, and writes the four variables in the layout the plugin reads.

One more thing the smoke run of 2026-09-13 (job 26645008) exposed. The
plugin's DIS is a uniform square of `clonemap pixel x 111 km` (9,250 m) on
every cell, and it rescales the recharge it hands MODFLOW by
`cellarea / (delrow*delcol)` so the volume comes out right on the true cell
area (`config_module.py`, `recharge_inp`). `get_cpr_param` passes the EVT
rate raw, so MODFLOW draws `rate x 85.6 km2` everywhere and `get_cpr_array`
then divides the volume by the true area: the capillary rise returned to VIC
is the physical rate times `85.6 km2 / true area`, i.e. 1/cos(lat), up to
6.7x at 81 N (measured: 57 mm/month against an 8.6 mm/month ceiling). With
`--scale-rate-to-dis-cell` the written `cprate` is the physical rate times
`cellarea / (delrow*delcol)`, computed exactly as the plugin computes its DIS
cell, so the EVT volume equals physical rate x true area and the depth that
comes back is the physical rate. The physical rate is kept as
`cprate_physical` for traceability; the plugin ignores it.

Verification (fails non-zero): grid identical to domain and to the plugin's
reference file; `max_moist` finite and > 0 on every domain cell; `cpsurface`
below `elev` everywhere; `cprate` >= 0, `cpdistinct` > 0 on every EVT cell;
read-back through the plugin's own call reproduces the arrays. With
`--initial-head` it also reports the EVT the MODFLOW EVT package would draw
at that head (nseg=1 linear ramp), so the expected `cpr_mm_month` magnitude is
known before the smoke run. A `.qa.json` sits beside the output.

Usage example:
    python build_coupled_capillary.py \
        --capillary /path/caprise_param/02_mfEVTinput/capillary_rise_benchmark.nc \
        --bundle /path/bundles/natural_v1/vic_global_5min_natural_static_soil-v10_root-b-zeng2001_v3.nc \
        --domain /path/vic_global_5min_domain_nogl.nc \
        --reference /path/static/global/capillary_rise_oc.nc \
        --initial-head /path/static/global/initial_head_gv2p41_5min_nogl.nc \
        --outdir /path/static/global --name capillary_rise_oc_v2.nc
"""

import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timezone

import numpy as np
import xarray as xr


def parse_args():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--capillary', required=True,
                   help="Owner's capillary parameter file (source of cprate, cpdistinct)")
    p.add_argument('--bundle', required=True,
                   help='VIC parameter bundle the coupled run uses (depth, bulk_density, soil_density, elev)')
    p.add_argument('--domain', required=True, help='VIC domain file (mask, area)')
    p.add_argument('--reference', required=True,
                   help="The plugin's current capillary file; grid and attributes are matched to it")
    p.add_argument('--initial-head', default=None,
                   help='Plugin initial-head file (gwl[layer,lat,lon]); enables the expected-EVT report')
    p.add_argument('--scale-rate-to-dis-cell', action='store_true',
                   help='write cprate * cellarea/(delrow*delcol) so MODFLOW EVT volumes come out on the true cell area')
    p.add_argument('--cell-area', default=None, help="the plugin's cellarea file (cell_area_oc.nc); needed with --scale-rate-to-dis-cell")
    p.add_argument('--clonemap', default=None, help='the plugin clonemap GeoTIFF; DIS cell = pixel size * 111 * 1000, as config_module does')
    p.add_argument('--dis-cell-size', type=float, default=None, help='override the DIS cell size in m (delr = delc)')
    p.add_argument('--outdir', required=True)
    p.add_argument('--name', default='capillary_rise_oc_v2.nc')
    p.add_argument('--report', default=None, help='QA json path (default: <output>.qa.json)')
    p.add_argument('--overwrite', action='store_true')
    return p.parse_args()


def stats(v, sel):
    x = v[sel & np.isfinite(v)]
    if x.size == 0:
        return None
    return {'n': int(x.size), 'min': float(x.min()), 'p05': float(np.percentile(x, 5)),
            'p50': float(np.percentile(x, 50)), 'mean': float(x.mean()),
            'p95': float(np.percentile(x, 95)), 'max': float(x.max())}


def md5(path):
    h = hashlib.md5()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 22), b''):
            h.update(chunk)
    return h.hexdigest()


def main():
    args = parse_args()
    os.makedirs(args.outdir, exist_ok=True)
    out_path = os.path.join(args.outdir, args.name)
    if os.path.exists(out_path) and not args.overwrite:
        sys.exit('ERROR: %s exists (use --overwrite).' % out_path)

    dom = xr.open_dataset(args.domain)
    lat, lon = dom['lat'].values, dom['lon'].values
    land = np.nan_to_num(dom['mask'].values) == 1
    area = dom['area'].values.astype(np.float64)

    src = xr.open_dataset(args.capillary)
    ref = xr.open_dataset(args.reference)
    bun = xr.open_dataset(args.bundle)
    for name, ds in (('capillary', src), ('reference', ref), ('bundle', bun)):
        if not (np.allclose(ds['lat'].values, lat, atol=1e-6) and
                np.allclose(ds['lon'].values, lon, atol=1e-6)):
            sys.exit('ERROR: %s is not on the domain grid.' % name)

    # --- the owner's parameters, verbatim, restricted to the domain --------------
    cprate_phys = np.where(land, src['cprate'].values.astype(np.float64), np.nan)
    cpdistinct = np.where(land, src['cpdistinct'].values.astype(np.float64), np.nan)
    factor, dis_cell = None, None
    if args.scale_rate_to_dis_cell:
        if not args.cell_area:
            sys.exit('ERROR: --scale-rate-to-dis-cell needs --cell-area')
        if args.dis_cell_size:
            dis_cell = float(args.dis_cell_size)
        elif args.clonemap:
            from osgeo import gdal
            gt = gdal.Open(args.clonemap).GetGeoTransform()
            dis_cell = (gt[1] * 111 * 1000, abs(gt[5]) * 111 * 1000)   # delrow, delcol as config_module
        else:
            sys.exit('ERROR: --scale-rate-to-dis-cell needs --clonemap or --dis-cell-size')
        drow, dcol = (dis_cell, dis_cell) if np.isscalar(dis_cell) else dis_cell
        cellarea = xr.open_dataarray(args.cell_area).values.astype(np.float64)   # the plugin's own call
        if cellarea.ndim == 3:
            cellarea = cellarea[0]
        factor = cellarea / (drow * dcol)
        cprate = np.where(land, cprate_phys * factor, np.nan)
        dis_cell = (float(drow), float(dcol))
    else:
        cprate = cprate_phys

    # --- geometry and capacity from the bundle the run uses ---------------------
    depth = bun['depth'].values.astype(np.float64)             # m, (nlayer, lat, lon)
    bd = bun['bulk_density'].values.astype(np.float64)
    sd = bun['soil_density'].values.astype(np.float64)
    elev = bun['elev'].values.astype(np.float64)
    porosity = 1.0 - bd / sd
    max_moist = depth * porosity * 1000.0                      # mm, VIC soil_con.max_moist
    cpsurface = elev - depth.sum(axis=0)                       # m, bottom of the VIC column
    max_moist = np.where(land[None, :, :], max_moist, np.nan)
    cpsurface = np.where(land, cpsurface, np.nan)

    # --- what the plugin will register --------------------------------------------
    evt = land & np.isfinite(cpsurface) & np.isfinite(cprate) & np.isfinite(cpdistinct) & (cprate != 0)

    # --- write, in the reference layout -------------------------------------------
    def attrs_of(var):
        return {k: v for k, v in ref[var].attrs.items() if k != '_FillValue'}
    ds = xr.Dataset(
        {'cpsurface': (('lat', 'lon'), cpsurface),
         'cprate': (('lat', 'lon'), cprate),
         'cpdistinct': (('lat', 'lon'), cpdistinct),
         'max_moist': (('nlayer', 'lat', 'lon'), max_moist),
         'cprate_physical': (('lat', 'lon'), cprate_phys)},
        coords={'lat': lat, 'lon': lon, 'nlayer': np.array([1, 2, 3], dtype=np.int32)})
    for v in ('cpsurface', 'cprate', 'cpdistinct', 'max_moist'):
        ds[v].attrs = attrs_of(v)
    ds['cpsurface'].attrs['description'] = 'bundle elev minus total bundle soil depth (bottom of the VIC soil column)'
    ds['cprate_physical'].attrs = dict(attrs_of('cprate'), description="the owner's maximum capillary flux, unscaled (not read by the plugin)")
    if factor is not None:
        ds['cprate'].attrs['description'] = ('physical maximum capillary flux x cellarea/(delrow*delcol): MODFLOW EVT '
                                             'multiplies the rate by the uniform DIS cell, so this makes the EVT volume '
                                             'equal physical rate x true cell area')
        ds['cprate'].attrs['dis_cell_m'] = list(dis_cell)
    ds['max_moist'].attrs['description'] = 'depth * (1 - bulk_density/soil_density) * 1000 from the bundle, every domain cell'
    ds['lat'].attrs = {'standard_name': 'latitude', 'long_name': 'latitude', 'units': 'degrees_north', 'axis': 'Y'}
    ds['lon'].attrs = {'standard_name': 'longitude', 'long_name': 'longitude', 'units': 'degrees_east', 'axis': 'X'}
    ds.attrs = {
        'description': ('Capillary-rise parameters for the coupled FOC path: cprate/cpdistinct from the '
                        "owner's parameter file, cpsurface/max_moist recomputed from the VIC soil bundle "
                        'the coupled run uses, restricted to the VIC domain'),
        'source_capillary': args.capillary, 'source_capillary_md5': md5(args.capillary),
        'source_bundle': args.bundle, 'source_bundle_md5': md5(args.bundle),
        'domain': args.domain, 'replaces': args.reference,
        'created': datetime.now(timezone.utc).isoformat(), 'created_by': os.path.basename(__file__),
    }
    enc = {v: {'dtype': 'float64', '_FillValue': np.nan, 'zlib': True, 'complevel': 4,
               'chunksizes': (3, 240, 480) if v == 'max_moist' else (240, 480)}
           for v in ('cpsurface', 'cprate', 'cpdistinct', 'max_moist', 'cprate_physical')}
    ds.to_netcdf(out_path, encoding=enc)
    print('written ->', out_path, flush=True)

    # --- verification ----------------------------------------------------------------
    back = xr.open_dataset(out_path)                            # the plugin's own call
    b_mm = back['max_moist'].values
    b_cs, b_cr, b_cd = (back[v].values for v in ('cpsurface', 'cprate', 'cpdistinct'))
    checks = {
        'grid_matches_domain': bool(np.allclose(back['lat'].values, lat) and np.allclose(back['lon'].values, lon)),
        'max_moist_finite_positive_on_every_domain_cell': bool(np.all(np.isfinite(b_mm[:, land]) & (b_mm[:, land] > 0))),
        'max_moist_nan_outside_domain': bool(np.all(np.isnan(b_mm[:, ~land]))),
        'cpsurface_finite_on_every_domain_cell': bool(np.all(np.isfinite(b_cs[land]))),
        'cpsurface_below_elev_everywhere': bool(np.all(b_cs[land] < elev[land])),
        'cprate_nonnegative_where_finite': bool(np.all(b_cr[land & np.isfinite(b_cr)] >= 0)),
        'cpdistinct_positive_on_evt_cells': bool(np.all(b_cd[evt] > 0)),
        'no_evt_outside_domain': bool(np.sum(np.isfinite(b_cr[~land]) & (b_cr[~land] != 0)) == 0),
        'readback_matches_arrays': bool(np.allclose(b_mm, max_moist, equal_nan=True) and
                                        np.allclose(b_cs, cpsurface, equal_nan=True) and
                                        np.allclose(b_cr, cprate, equal_nan=True) and
                                        np.allclose(b_cd, cpdistinct, equal_nan=True)),
        'cpdistinct_unchanged_from_source_in_domain': bool(
            np.allclose(b_cd[land], src['cpdistinct'].values[land], equal_nan=True)),
        'cprate_physical_unchanged_from_source_in_domain': bool(
            np.allclose(back['cprate_physical'].values[land], src['cprate'].values[land], equal_nan=True)),
        'cprate_equals_physical_times_dis_factor': bool(
            np.allclose(b_cr[evt], (cprate_phys * factor)[evt]) if factor is not None else np.allclose(b_cr[evt], cprate_phys[evt])),
    }

    src_mm = src['max_moist'].values.astype(np.float64) if 'max_moist' in src else None
    ref_mm = ref['max_moist'].values.astype(np.float64)
    layers = {}
    for l in range(3):
        d_src = (src_mm[l] - max_moist[l]) if src_mm is not None else None
        d_ref = ref_mm[l] - max_moist[l]
        layers['layer%d' % (l + 1)] = {
            'new_bundle': stats(max_moist[l], land),
            'depth_m': stats(depth[l], land),
            'porosity': stats(porosity[l], land),
            'source_minus_new': stats(d_src, land) if d_src is not None else None,
            'source_zero_cells_in_domain': int(np.sum((src_mm[l] == 0) & land)) if src_mm is not None else None,
            'source_cells_abs_diff_gt_1mm': int(np.sum(land & np.isfinite(d_src) & (np.abs(d_src) > 1))) if d_src is not None else None,
            'reference_minus_new': stats(d_ref, land),
        }
    src_cs = src['cpsurface'].values.astype(np.float64)
    qa = {
        'created': datetime.now(timezone.utc).isoformat(), 'created_by': os.path.basename(__file__),
        'output': out_path, 'output_md5': md5(out_path),
        'inputs': {'capillary': args.capillary, 'bundle': args.bundle, 'domain': args.domain,
                   'reference': args.reference, 'initial_head': args.initial_head},
        'n_domain_cells': int(land.sum()),
        'evt_cells_registered': int(evt.sum()),
        'evt_fraction_of_domain': float(evt.sum() / land.sum()),
        'cprate_nan_in_domain': int(np.sum(land & np.isnan(cprate))),
        'cprate_zero_in_domain': int(np.sum(land & (cprate == 0))),
        'cprate_physical_mm_per_day_on_evt_cells': stats(cprate_phys * 1000.0, evt),
        'cprate_written_mm_per_day_on_evt_cells': stats(cprate * 1000.0, evt),
        'dis_cell_m': dis_cell, 'dis_scale_factor_on_evt_cells': stats(factor, evt) if factor is not None else None,
        'cpdistinct_m_on_evt_cells': stats(cpdistinct, evt),
        'cpsurface_m': stats(cpsurface, land),
        'soil_column_m_new': stats(depth.sum(axis=0), land),
        'cpsurface_source_minus_new_m': stats(src_cs - cpsurface, land),
        'max_moist': layers,
        'checks': checks,
    }

    if args.initial_head:
        ih = xr.open_dataset(args.initial_head)
        hv = [v for v in ih.data_vars if ih[v].ndim >= 2][0]
        h = ih[hv].values.astype(np.float64)
        h = h[0] if h.ndim == 3 else h
        with np.errstate(divide='ignore', invalid='ignore'):
            frac = np.clip((h - (cpsurface - cpdistinct)) / cpdistinct, 0.0, 1.0)
        frac = np.where(evt, frac, 0.0)
        q_m3_d = cprate_phys * frac * area                      # what the EVT budget would hold
        mm_month = cprate_phys * frac * 1000.0 * 30.0
        active = evt & (frac > 0)
        qa['expected_evt_at_initial_head'] = {
            'head_variable': hv,
            'cells_with_evt_gt_0': int(active.sum()),
            'cells_at_full_rate': int(np.sum(evt & (frac >= 1))),
            'global_m3_per_day': float(np.nansum(q_m3_d[evt])),
            'domain_mean_mm_per_year': float(np.nansum(q_m3_d[evt]) * 365.0 / np.nansum(area[land]) * 1000.0),
            'mm_per_30day_month_on_active_cells': stats(mm_month, active),
            'cells_above_50_mm_month': int(np.sum(active & (mm_month > 50))),
            'depth_head_below_cpsurface_m_on_evt_cells': stats(cpsurface - h, evt),
        }

    ok = all(checks.values())
    qa['all_checks_passed'] = bool(ok)
    print(json.dumps(qa, indent=2), flush=True)
    report = args.report or (out_path + '.qa.json')
    with open(report, 'w') as f:
        json.dump(qa, f, indent=2)
    print('QA ->', report, flush=True)
    if not ok:
        sys.exit('ERROR: verification failed: %s' % [k for k, v in checks.items() if not v])
    print('all checks passed', flush=True)


if __name__ == '__main__':
    main()
