#!/usr/bin/env python
"""Restart check for the coupled run: continuous month N vs restarted month N.

Tree A ran months 1..N in one job; tree B ran 1..N-1, then `--restart` for
month N. If segmenting is safe, month N is bitwise identical in both trees:
every VIC output variable, the MODFLOW head, and (for FOC, which rewrites the
state after each month) the VIC state written at the end of month N. netCDF
md5 is not the criterion (timestamps differ); values and NaN patterns are.

Generalises the POC check of 2026-09-07 (`restart_check.py` on Snellius) to
any tree pair, coupling and month, and adds the state comparison.

Usage example:
    python compare_coupled_restart.py --tree-a Simulation_focrstA --tree-b Simulation_focrstB \
        --coupling foc --month 1979-03 --state --report focrst.json
"""
import argparse
import calendar
import json
import os
import sys

import numpy as np
import xarray as xr


def parse_args():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--tree-a', required=True, help='continuous run (CPL_SIM tree)')
    p.add_argument('--tree-b', required=True, help='restarted run (CPL_SIM tree)')
    p.add_argument('--mode', default='nat')
    p.add_argument('--coupling', required=True, choices=['poc', 'foc'])
    p.add_argument('--vic-out-suffix', default='5min_nogl')
    p.add_argument('--month', required=True, help='YYYY-MM, the month run after the restart')
    p.add_argument('--state', action='store_true',
                   help='also compare the VIC state written at the end of --month (large; run on a compute node)')
    p.add_argument('--report', default=None)
    return p.parse_args()


def compare(label, a, b, out):
    print('=' * 72)
    print(label, ' variables', len(a.data_vars))
    ok = True
    if set(a.data_vars) != set(b.data_vars):
        print('  variable sets differ:', sorted(set(a.data_vars) ^ set(b.data_vars)))
        out[label] = {'identical': False, 'reason': 'variable sets differ'}
        return False
    rows = {}
    for v in sorted(a.data_vars):
        x = np.asarray(a[v].values, dtype=np.float64)
        y = np.asarray(b[v].values, dtype=np.float64)
        if x.shape != y.shape:
            print('  %-24s shapes differ %s vs %s' % (v, x.shape, y.shape))
            rows[v] = {'identical': False, 'reason': 'shape'}; ok = False; continue
        both_nan = np.isnan(x) & np.isnan(y)
        d = np.where(both_nan, 0.0, np.abs(x - y))
        nan_mismatch = int(np.sum(np.isnan(x) != np.isnan(y)))
        mx = float(np.nanmax(d)) if d.size else 0.0
        nd = int(np.sum(d > 0))
        ident = (mx == 0.0) and nan_mismatch == 0
        ok &= ident
        rows[v] = {'identical': ident, 'max_abs_diff': mx, 'n_diff': nd, 'nan_mismatch': nan_mismatch}
        print('  %-24s identical=%-5s max|diff|=%.6g n_diff=%s nan_mismatch=%d'
              % (v, ident, mx, format(nd, ','), nan_mismatch))
    out[label] = {'identical': ok, 'variables': rows}
    return ok


def compare_state(label, pa, pb, out):
    """STATE_* variables compared raw (no mask/scale), one slice of the first dimension at a time."""
    import netCDF4 as nc
    print('=' * 72)
    ok, rows = True, {}
    with nc.Dataset(pa) as a, nc.Dataset(pb) as b:
        names = [v for v in a.variables if v.startswith('STATE_')]
        print(label, ' variables', len(names))
        if set(names) != set(v for v in b.variables if v.startswith('STATE_')):
            out[label] = {'identical': False, 'reason': 'variable sets differ'}; return False
        for v in sorted(names):
            va, vb = a.variables[v], b.variables[v]
            va.set_auto_maskandscale(False); vb.set_auto_maskandscale(False)
            if va.shape != vb.shape:
                rows[v] = {'identical': False, 'reason': 'shape'}; ok = False
                print('  %-24s shapes differ' % v); continue
            mx, nd = 0.0, 0
            slices = range(va.shape[0]) if va.ndim >= 3 else [slice(None)]
            for i in slices:
                x = np.asarray(va[i], dtype=np.float64); y = np.asarray(vb[i], dtype=np.float64)
                d = np.abs(x - y)
                if d.size:
                    mx = max(mx, float(np.max(d))); nd += int(np.sum(d > 0))
            ident = (mx == 0.0)
            ok &= ident
            rows[v] = {'identical': ident, 'max_abs_diff': mx, 'n_diff': nd}
            print('  %-24s identical=%-5s max|diff|=%.6g n_diff=%s' % (v, ident, mx, format(nd, ',')))
    out[label] = {'identical': ok, 'variables': rows}
    return ok


def main():
    args = parse_args()
    y, m = (int(s) for s in args.month.split('-'))
    mc = '%s_%s' % (args.mode, args.coupling)
    last = calendar.monthrange(y, m)[1]
    ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
    pairs = [
        ('VIC monthly output', 'result/global/vic/%s/%s_%s.%04d-%02d.nc' % (mc, mc, args.vic_out_suffix, y, m)),
        ('MODFLOW head', 'result/global/modflow/gwl/%s/mf_%s_gwl_%04d%02d%02d.nc' % (mc, mc, y, m, last)),
    ]
    if args.coupling == 'foc':
        pairs.append(('capillary rise export', 'result/global/modflow/capillary/global_%s_capillary_rise.nc' % mc))
    if args.state:
        pairs.append(('VIC state (end of month)', 'state/global/vic/%s_state_file_.%04d%02d01_00000.nc' % (mc, ny, nm)))

    out, allok = {}, True
    for label, rel in pairs:
        pa, pb = os.path.join(args.tree_a, rel), os.path.join(args.tree_b, rel)
        if label.startswith('capillary'):                        # one file per run, one time step per month
            if not (os.path.exists(pa) and os.path.exists(pb)):
                print(label, ': missing export in one tree'); out[label] = {'identical': False}; allok = False; continue
            a, b = xr.open_dataset(pa), xr.open_dataset(pb)
            ta = [str(t)[:7] for t in a['time'].values]; tb = [str(t)[:7] for t in b['time'].values]
            if args.month not in ta or args.month not in tb:
                print(label, ': month missing', ta, tb); out[label] = {'identical': False}; allok = False; continue
            a = a.isel(time=ta.index(args.month)); b = b.isel(time=tb.index(args.month))
            a = a[['capillary_rise']]; b = b[['capillary_rise']]
        else:
            for pth in (pa, pb):
                if not os.path.exists(pth):
                    print(label, ': missing', pth); out[label] = {'identical': False, 'missing': pth}; allok = False
            if label in out:
                continue
            if label.startswith('VIC state'):
                allok &= compare_state(label, pa, pb, out)
                continue
            a = xr.open_dataset(pa, mask_and_scale=False); b = xr.open_dataset(pb, mask_and_scale=False)
        allok &= compare(label, a, b, out)
    print('=' * 72)
    print('RESULT:', 'restart and continuous run are bitwise identical' if allok else 'DIFFERENCES FOUND, see above')
    out['all_identical'] = bool(allok)
    if args.report:
        with open(args.report, 'w') as f:
            json.dump(out, f, indent=2)
        print('report ->', args.report)
    sys.exit(0 if allok else 1)


if __name__ == '__main__':
    main()
