#!/usr/bin/env python
"""What the FOC path changes against POC over the same months.

Two coupled trees that ran the same months from the same inputs, one with
`--coupling poc` and one with `--coupling foc`. FOC adds the capillary-rise
write-back into the VIC state, so month 1's VIC output is identical and
everything after is the effect of that one path. Per month and variable this
reports the domain area-weighted mean in both runs, the mean and largest
per-cell difference, the number of cells that differ, and the same split into
cells that received capillary rise and cells that did not (from the FOC
driver's `capillary_rise` export). Heads are compared the same way.

Usage example:
    python compare_coupled_foc_poc.py --foc-tree Simulation_focrstA --poc-tree Simulation_rstA \
        --months 1979-01 1979-02 1979-03 --domain vic_global_5min_domain_nogl.nc --report foc_vs_poc.json
"""
import argparse
import calendar
import json
import os

import netCDF4 as nc
import numpy as np
import xarray as xr

DEFAULT_VARS = ['OUT_SOIL_MOIST', 'OUT_SOIL_LIQ', 'OUT_EVAP', 'OUT_RUNOFF', 'OUT_BASEFLOW',
                'OUT_DISCHARGE', 'OUT_GWRECHARGE', 'OUT_RECHARGE', 'OUT_WATER_ERROR', 'OUT_SWE']


def parse_args():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--foc-tree', required=True)
    p.add_argument('--poc-tree', required=True)
    p.add_argument('--mode', default='nat')
    p.add_argument('--vic-out-suffix', default='5min_nogl')
    p.add_argument('--months', nargs='+', required=True, help='YYYY-MM ...')
    p.add_argument('--domain', required=True)
    p.add_argument('--variables', nargs='*', default=DEFAULT_VARS)
    p.add_argument('--report', default=None)
    return p.parse_args()


def wmean(x, w, sel):
    ok = sel & np.isfinite(x)
    return float(np.sum(x[ok] * w[ok]) / np.sum(w[ok])) if ok.any() else None


def row(xf, xp, w, sel):
    d = xf - xp
    ok = sel & np.isfinite(d)
    return {
        'foc_mean': wmean(xf, w, sel), 'poc_mean': wmean(xp, w, sel),
        'diff_mean': wmean(d, w, sel),
        'diff_abs_max': float(np.max(np.abs(d[ok]))) if ok.any() else None,
        'diff_p50_abs': float(np.median(np.abs(d[ok]))) if ok.any() else None,
        'cells_differing': int(np.sum(ok & (d != 0))),
        'cells_in_selection': int(sel.sum()),
    }


def main():
    args = parse_args()
    dom = xr.open_dataset(args.domain)
    land = np.nan_to_num(dom['mask'].values) == 1
    area = dom['area'].values.astype(np.float64)
    foc, poc = '%s_foc' % args.mode, '%s_poc' % args.mode
    cpr_file = os.path.join(args.foc_tree, 'result/global/modflow/capillary/global_%s_capillary_rise.nc' % foc)
    out = {'foc_tree': args.foc_tree, 'poc_tree': args.poc_tree, 'months': {}}

    for mon in args.months:
        y, m = (int(s) for s in mon.split('-'))
        days = calendar.monthrange(y, m)[1]
        rec = {}
        cpr_pos = np.zeros_like(land)
        if os.path.exists(cpr_file):
            with nc.Dataset(cpr_file) as ds:
                t = ds.variables['time']
                times = nc.num2date(t[:], t.units, getattr(t, 'calendar', 'standard'))
                idx = [i for i, d in enumerate(times) if d.year == y and d.month == m]
                if idx:
                    cpr = np.array(ds.variables['capillary_rise'][idx[-1]], dtype=np.float64)
                    cpr_pos = land & (cpr > 0)
                    rec['capillary_rise_mm_month'] = {'cells_gt_0': int(cpr_pos.sum()),
                                                      'mean_on_positive': float(np.mean(cpr[cpr_pos])) if cpr_pos.any() else None,
                                                      'max': float(np.nanmax(np.where(land, cpr, np.nan)))}
        fa = os.path.join(args.foc_tree, 'result/global/vic/%s/%s_%s.%04d-%02d.nc' % (foc, foc, args.vic_out_suffix, y, m))
        fp = os.path.join(args.poc_tree, 'result/global/vic/%s/%s_%s.%04d-%02d.nc' % (poc, poc, args.vic_out_suffix, y, m))
        if os.path.exists(fa) and os.path.exists(fp):
            a, b = xr.open_dataset(fa), xr.open_dataset(fp)
            rec['vic'] = {}
            for v in args.variables:
                if v not in a or v not in b:
                    continue
                xa, xb = a[v].values.astype(np.float64), b[v].values.astype(np.float64)
                if 'time' in a[v].dims:
                    xa, xb = xa.mean(axis=a[v].dims.index('time')), xb.mean(axis=b[v].dims.index('time'))
                if xa.ndim == 3:                                  # nlayer
                    for l in range(xa.shape[0]):
                        rec['vic']['%s_l%d' % (v, l + 1)] = {
                            'all': row(xa[l], xb[l], area, land),
                            'cpr_cells': row(xa[l], xb[l], area, cpr_pos),
                            'other_cells': row(xa[l], xb[l], area, land & ~cpr_pos)}
                else:
                    rec['vic'][v] = {'all': row(xa, xb, area, land),
                                     'cpr_cells': row(xa, xb, area, cpr_pos),
                                     'other_cells': row(xa, xb, area, land & ~cpr_pos)}
        else:
            rec['vic'] = 'missing: %s or %s' % (fa, fp)
        ga = os.path.join(args.foc_tree, 'result/global/modflow/gwl/%s/mf_%s_gwl_%04d%02d%02d.nc' % (foc, foc, y, m, days))
        gp = os.path.join(args.poc_tree, 'result/global/modflow/gwl/%s/mf_%s_gwl_%04d%02d%02d.nc' % (poc, poc, y, m, days))
        if os.path.exists(ga) and os.path.exists(gp):
            ha, hb = xr.open_dataset(ga)['gwl'].values[0].astype(np.float64), xr.open_dataset(gp)['gwl'].values[0].astype(np.float64)
            rec['gwl_layer1'] = {'all': row(ha, hb, area, land), 'cpr_cells': row(ha, hb, area, cpr_pos),
                                 'other_cells': row(ha, hb, area, land & ~cpr_pos)}
        out['months'][mon] = rec
        print('==', mon)
        for k, v in rec.get('vic', {}).items() if isinstance(rec.get('vic'), dict) else []:
            r = v['all']
            print('  %-20s foc=%-12.6g poc=%-12.6g dmean=%-11.4g |d|max=%-10.4g n_diff=%s   cpr-cells dmean=%s'
                  % (k, r['foc_mean'], r['poc_mean'], r['diff_mean'], r['diff_abs_max'], format(r['cells_differing'], ','),
                     v['cpr_cells']['diff_mean']))
        if 'gwl_layer1' in rec:
            r = rec['gwl_layer1']['all']
            print('  %-20s foc=%-12.6g poc=%-12.6g dmean=%-11.4g |d|max=%-10.4g n_diff=%s'
                  % ('gwl_layer1', r['foc_mean'], r['poc_mean'], r['diff_mean'], r['diff_abs_max'], format(r['cells_differing'], ',')))
    if args.report:
        with open(args.report, 'w') as f:
            json.dump(out, f, indent=2)
        print('report ->', args.report)


if __name__ == '__main__':
    main()
