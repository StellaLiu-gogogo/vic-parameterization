#!/usr/bin/env python
"""Compare MODFLOW 6 steady-state subset runs with each other and with a
windowed global run.

Reads the products `mf6_steady_state.py` writes for a run tag --
`mf_ss_<tag>_report.json`, `mf_ss_<tag>_wtd.nc`, `mf_ss_<tag>_gwl.nc`,
`mf_ss_<tag>_baseflow.nc` -- and puts the budget terms and the head/water-table
statistics of several runs side by side.

A global run is cut to the subset window before it is compared. That
comparison is deliberately coarse: a subset run makes its window edges
no-flow, so its lateral exchange with the rest of the world is missing and its
budget cannot equal a slice of the global one. Two subset runs of the SAME
window, on the other hand, differ only in their inputs, which is what makes a
before/after pair worth reading.

Usage example:
    python compare_ss_subset.py \
        --run before=/scratch/mf_ss_smoke:phsmoke \
        --run after=/scratch/mf_ss_smoke:p41smoke \
        --global-run gv2=/path/10mf_ss_rebuild:gv2 \
        --subset 45,52,-5,10 \
        --out /scratch/mf_ss_smoke/compare.json \
        --md /scratch/mf_ss_smoke/compare.md
"""

import argparse
import json
import os
from datetime import datetime, timezone

import numpy as np
import xarray as xr

BUDGET_KEYS = ['RCH_in', 'RIV_leakage_in', 'RIV_baseflow_out', 'DRN_out',
               'CHD_in', 'CHD_out', 'total_in_m3day', 'total_out_m3day',
               'discrepancy_pct']


def parse_args():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--run', action='append', default=[], metavar='LABEL=DIR:TAG',
                   help='A subset run to include; repeatable')
    p.add_argument('--global-run', action='append', default=[], metavar='LABEL=DIR:TAG',
                   help='A global run, cut to --subset before comparing; repeatable')
    p.add_argument('--subset', required=True, help='latmin,latmax,lonmin,lonmax')
    p.add_argument('--out', required=True, help='Output JSON path')
    p.add_argument('--md', default=None, help='Optional markdown path')
    return p.parse_args()


def split_spec(spec):
    label, rest = spec.split('=', 1)
    d, tag = rest.rsplit(':', 1)
    return label, d, tag


def head_stats(d, tag, window=None):
    """Water-table and head statistics for one run, optionally windowed."""
    out = {}
    for kind, var in (('wtd', 'wtd'), ('wtd', 'wtd_landsurface'), ('gwl', 'head_top')):
        path = os.path.join(d, 'mf_ss_%s_%s.nc' % (tag, kind))
        if not os.path.exists(path):
            continue
        ds = xr.open_dataset(path)
        if var not in ds:
            continue
        da = ds[var]
        if window:
            la0, la1, lo0, lo1 = window
            da = da.sel(lat=slice(la0, la1), lon=slice(lo0, lo1))
        v = da.values.astype(np.float64)
        ok = np.isfinite(v)
        if not ok.any():
            continue
        out[var] = {
            'n_valid': int(ok.sum()),
            'min': float(np.nanmin(v)), 'max': float(np.nanmax(v)),
            'mean': float(np.nanmean(v)),
            'p05': float(np.nanpercentile(v[ok], 5)),
            'p50': float(np.nanpercentile(v[ok], 50)),
            'p95': float(np.nanpercentile(v[ok], 95)),
        }
    bf = os.path.join(d, 'mf_ss_%s_baseflow.nc' % tag)
    if os.path.exists(bf):
        ds = xr.open_dataset(bf)
        for var in ds.data_vars:
            da = ds[var]
            if 'lat' not in da.dims:
                continue
            if window:
                la0, la1, lo0, lo1 = window
                da = da.sel(lat=slice(la0, la1), lon=slice(lo0, lo1))
            v = da.values.astype(np.float64)
            out.setdefault('baseflow', {})[var] = {
                'sum': float(np.nansum(v)),
                'mean': float(np.nanmean(v)),
            }
    return out


def main():
    args = parse_args()
    window = tuple(float(x) for x in args.subset.split(','))

    report = {
        'script': os.path.basename(__file__),
        'created_utc': datetime.now(timezone.utc).isoformat(),
        'subset': args.subset,
        'note': ('Subset runs make their window edges no-flow, so a subset budget '
                 'is not a slice of the global budget. Only the two subset runs of '
                 'the same window are directly comparable with each other.'),
        'runs': {},
    }
    for spec in args.run:
        label, d, tag = split_spec(spec)
        with open(os.path.join(d, 'mf_ss_%s_report.json' % tag)) as f:
            rep = json.load(f)
        report['runs'][label] = {
            'kind': 'subset', 'dir': d, 'tag': tag,
            'inputs': rep.get('inputs', {}), 'domain': rep.get('domain', {}),
            'packages': rep.get('packages', {}), 'budget_m3day': rep.get('budget_m3day', {}),
            'heads': rep.get('heads', {}),
            'fields': head_stats(d, tag),
        }
    for spec in args.global_run:
        label, d, tag = split_spec(spec)
        with open(os.path.join(d, 'mf_ss_%s_report.json' % tag)) as f:
            rep = json.load(f)
        report['runs'][label] = {
            'kind': 'global, cut to the subset window', 'dir': d, 'tag': tag,
            'inputs': rep.get('inputs', {}),
            'budget_m3day_GLOBAL': rep.get('budget_m3day', {}),
            'heads_GLOBAL': rep.get('heads', {}),
            'fields': head_stats(d, tag, window=window),
        }

    with open(args.out, 'w') as f:
        json.dump(report, f, indent=2)
    print('comparison JSON ->', args.out, flush=True)

    if not args.md:
        return
    labels = list(report['runs'])
    sub = [l for l in labels if report['runs'][l]['kind'] == 'subset']
    L = ['# MODFLOW steady-state subset comparison', '',
         'Generated %s by `%s`. Window `%s`.'
         % (report['created_utc'], report['script'], args.subset), '',
         report['note'], '', '## Inputs each run read', '']
    L += ['| run | RECHARGE_INPUT | DISCHARGE_INPUT | BANKFULL_DISCHARGE_INPUT |',
          '| --- | --- | --- | --- |']
    for l in labels:
        i = report['runs'][l]['inputs']
        L.append('| %s | `%s` | `%s` | `%s` |'
                 % (l, os.path.basename(i.get('RECHARGE_INPUT', '-')),
                    os.path.basename(i.get('DISCHARGE_INPUT', '-')),
                    os.path.basename(i.get('BANKFULL_DISCHARGE_INPUT', '-'))))
    L += ['', '## Budget of the subset runs (m3/day)', '']
    L += ['| term | ' + ' | '.join(sub) + (' | after/before |' if len(sub) == 2 else ' |'),
          '| --- | ' + ' | '.join(['---'] * len(sub)) + (' | --- |' if len(sub) == 2 else ' |')]
    for k in BUDGET_KEYS:
        vals = [report['runs'][l]['budget_m3day'].get(k) for l in sub]
        cells = ['-' if v is None else ('%.6g' % v) for v in vals]
        row = '| %s | %s |' % (k, ' | '.join(cells))
        if len(sub) == 2 and all(v is not None for v in vals) and vals[0] not in (0, None):
            row = row[:-1] + ' %.4f |' % (vals[1] / vals[0])
        L.append(row)
    L += ['', '## Package counts', '',
          '| quantity | ' + ' | '.join(sub) + ' |',
          '| --- | ' + ' | '.join(['---'] * len(sub)) + ' |']
    for grp, key in (('rch', 'n_rch_entries'), ('rch', 'n_negative_recharge_cells'),
                     ('riv', 'n_riv_entries'), ('riv', 'n_true_river_cells'),
                     ('riv', 'n_drain_style_cells'), ('riv', 'n_slope_floored_large_rivers'),
                     ('drn', 'n_drn_entries'), ('chd', 'n_chd_entries')):
        vals = [report['runs'][l]['packages'].get(grp, {}).get(key) for l in sub]
        L.append('| %s.%s | %s |' % (grp, key,
                                     ' | '.join('-' if v is None else '{:,}'.format(v) for v in vals)))
    L += ['', '## Water table depth in the window (m below surface)', '',
          '| run | n valid | min | p5 | p50 | p95 | max | mean |',
          '| --- | --- | --- | --- | --- | --- | --- | --- |']
    for l in labels:
        st = report['runs'][l]['fields'].get('wtd')
        if not st:
            continue
        L.append('| %s | %s | %.2f | %.2f | %.2f | %.2f | %.2f | %.2f |'
                 % (l, '{:,}'.format(st['n_valid']), st['min'], st['p05'],
                    st['p50'], st['p95'], st['max'], st['mean']))
    L.append('')
    with open(args.md, 'w') as f:
        f.write('\n'.join(L))
    print('comparison markdown ->', args.md, flush=True)


if __name__ == '__main__':
    main()
