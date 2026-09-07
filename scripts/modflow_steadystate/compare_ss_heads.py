#!/usr/bin/env python
"""Cell-by-cell comparison of the head and water-table fields of two MODFLOW 6
steady-state runs on the same grid.

Companion to `compare_ss_subset.py`, which compares the budget terms and
package counts. This one is about the fields: how far the heads moved, where,
and whether the pathological cells (head above the land surface, water tables
hundreds of metres deep) became more or fewer.

The two runs must share a grid. Pass them as LABEL=DIR:TAG, oldest first --
the difference reported is second minus first, and for water-table depth a
positive difference means the water table got DEEPER.

Usage example:
    python compare_ss_heads.py \
        --run gv2=/path/10mf_ss_rebuild:gv2 \
        --run gv2p41=/path/10mf_ss_rebuild:gv2p41 \
        --domain /path/vic_global_5min_domain_nogl.nc \
        --recharge-pair /path/placeholder.nc=/path/new.nc \
        --outdir /path/qa --tag gv2_vs_gv2p41
"""

import argparse
import json
import os
from datetime import datetime, timezone

import numpy as np
import xarray as xr

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt                                   # noqa: E402
from matplotlib.colors import LogNorm, TwoSlopeNorm               # noqa: E402

LAT_BANDS = [(-56.0, -23.5, 'S extratropics'), (-23.5, 23.5, 'tropics'),
             (23.5, 50.0, 'N subtropics'), (50.0, 66.5, 'N midlatitudes'),
             (66.5, 84.0, 'Arctic')]


def parse_args():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--run', action='append', required=True, metavar='LABEL=DIR:TAG',
                   help='Exactly two, oldest first')
    p.add_argument('--domain', required=True, help='VIC domain NetCDF (mask, area)')
    p.add_argument('--recharge-pair', default=None, metavar='OLD.nc=NEW.nc',
                   help='Optional: the recharge products the two runs read, so the '
                        'head change can be binned by the recharge change that drove it')
    p.add_argument('--recharge-var', default='OUT_GWRECHARGE')
    p.add_argument('--outdir', required=True)
    p.add_argument('--tag', default='heads')
    p.add_argument('--no-figures', action='store_true')
    return p.parse_args()


def load(spec):
    label, rest = spec.split('=', 1)
    d, tag = rest.rsplit(':', 1)
    out = {'label': label, 'dir': d, 'tag': tag}
    g = xr.open_dataset(os.path.join(d, 'mf_ss_%s_gwl.nc' % tag))
    w = xr.open_dataset(os.path.join(d, 'mf_ss_%s_wtd.nc' % tag))
    out['h1'] = g['gwl_l1'].values.astype(np.float64)
    out['h2'] = g['gwl_l2'].values.astype(np.float64)
    out['wtd'] = w['wtd'].values.astype(np.float64)
    out['lat'] = g['lat'].values
    out['lon'] = g['lon'].values
    rp = os.path.join(d, 'mf_ss_%s_report.json' % tag)
    out['report'] = json.load(open(rp)) if os.path.exists(rp) else {}
    return out


def dist(v):
    v = v[np.isfinite(v)]
    if v.size == 0:
        return None
    return {'n': int(v.size), 'min': float(v.min()), 'max': float(v.max()),
            'mean': float(v.mean()),
            'p05': float(np.percentile(v, 5)), 'p25': float(np.percentile(v, 25)),
            'p50': float(np.percentile(v, 50)), 'p75': float(np.percentile(v, 75)),
            'p95': float(np.percentile(v, 95))}


def pathologies(wtd, ok):
    v = wtd[ok]
    return {'n_head_above_surface': int((v < 0).sum()),
            'n_wtd_lt_1m': int((v < 1).sum()),
            'n_wtd_gt_100m': int((v > 100).sum()),
            'n_wtd_gt_500m': int((v > 500).sum()),
            'n_wtd_lt_-100m': int((v < -100).sum())}


def global_map(v, lat, lon, title, path, mode, units, cmap=None):
    import cartopy.crs as ccrs
    fig = plt.figure(figsize=(13, 6.2))
    ax = plt.axes(projection=ccrs.PlateCarree())
    if mode == 'log':
        d = np.where(np.isfinite(v) & (v > 0), v, np.nan)
        f = d[np.isfinite(d)]
        m = ax.pcolormesh(lon, lat, d, cmap=cmap or 'viridis_r',
                          norm=LogNorm(vmin=max(np.percentile(f, 1), 0.1),
                                       vmax=np.percentile(f, 99.5)),
                          transform=ccrs.PlateCarree(), shading='auto')
    else:
        f = v[np.isfinite(v)]
        lim = float(np.percentile(np.abs(f), 99)) or 1.0
        m = ax.pcolormesh(lon, lat, v, cmap=cmap or 'RdBu_r',
                          norm=TwoSlopeNorm(vmin=-lim, vcenter=0.0, vmax=lim),
                          transform=ccrs.PlateCarree(), shading='auto')
    try:
        ax.coastlines(resolution='110m', linewidth=0.4, color='0.3')
    except Exception as exc:
        print('coastlines unavailable (%s)' % exc)
    ax.set_global()
    ax.set_title(title, fontsize=12)
    cb = fig.colorbar(m, ax=ax, orientation='vertical', shrink=0.75, pad=0.02, extend='both')
    cb.set_label(units)
    fig.tight_layout()
    fig.savefig(path, dpi=130, bbox_inches='tight')
    plt.close(fig)
    print('figure ->', path, flush=True)
    return path


def md_table(headers, rows):
    return '\n'.join(['| ' + ' | '.join(headers) + ' |',
                      '| ' + ' | '.join(['---'] * len(headers)) + ' |']
                     + ['| ' + ' | '.join(r) + ' |' for r in rows])


def f(x, n=2):
    if x is None:
        return '-'
    if isinstance(x, int):
        return '{:,}'.format(x)
    if not np.isfinite(x):
        return 'nan'
    return '{:,.{}f}'.format(x, n)


def main():
    args = parse_args()
    if len(args.run) != 2:
        raise SystemExit('ERROR: --run must be given exactly twice (oldest first)')
    os.makedirs(args.outdir, exist_ok=True)
    a, b = (load(s) for s in args.run)

    dom = xr.open_dataset(args.domain)
    lat, lon = dom['lat'].values, dom['lon'].values
    inside = dom['mask'].values == 1
    area = dom['area'].values.astype(np.float64)
    for r in (a, b):
        if r['h1'].shape != inside.shape:
            raise SystemExit('ERROR: %s is %s, domain is %s'
                             % (r['label'], r['h1'].shape, inside.shape))

    ok = inside & np.isfinite(a['h1']) & np.isfinite(b['h1'])
    d_h1 = np.where(ok, b['h1'] - a['h1'], np.nan)
    d_wtd = np.where(ok, b['wtd'] - a['wtd'], np.nan)

    rep = {
        'script': os.path.basename(__file__),
        'created_utc': datetime.now(timezone.utc).isoformat(),
        'domain': args.domain,
        'runs': {r['label']: {'dir': r['dir'], 'tag': r['tag'],
                              'inputs': r['report'].get('inputs', {}),
                              'budget_m3day': r['report'].get('budget_m3day', {}),
                              'packages': r['report'].get('packages', {})} for r in (a, b)},
        'n_cells_compared': int(ok.sum()),
        'fields': {},
        'difference_%s_minus_%s' % (b['label'], a['label']): {},
        'pathologies': {},
    }
    for r in (a, b):
        rep['fields'][r['label']] = {
            'head_top_layer_m': dist(np.where(ok, r['h1'], np.nan)),
            'head_bottom_layer_m': dist(np.where(ok, r['h2'], np.nan)),
            'water_table_depth_m': dist(np.where(ok, r['wtd'], np.nan)),
            'area_weighted_mean_wtd_m': float(
                np.sum(r['wtd'][ok] * area[ok]) / np.sum(area[ok])),
        }
        rep['pathologies'][r['label']] = pathologies(r['wtd'], ok)

    key = 'difference_%s_minus_%s' % (b['label'], a['label'])
    rep[key] = {
        'head_top_layer_m': dist(d_h1),
        'water_table_depth_m': dist(d_wtd),
        'n_deeper_gt_0p01m': int(np.nansum(d_wtd > 0.01)),
        'n_shallower_gt_0p01m': int(np.nansum(d_wtd < -0.01)),
        'n_abs_gt_1m': int(np.nansum(np.abs(d_wtd) > 1)),
        'n_abs_gt_10m': int(np.nansum(np.abs(d_wtd) > 10)),
        'n_abs_gt_100m': int(np.nansum(np.abs(d_wtd) > 100)),
        'pct_abs_gt_1m': float(100.0 * np.nansum(np.abs(d_wtd) > 1) / max(ok.sum(), 1)),
        'by_latitude_band': [],
    }
    lat2d = np.repeat(lat[:, None], inside.shape[1], axis=1)
    for lo, hi, name in LAT_BANDS:
        sel = ok & (lat2d >= lo) & (lat2d < hi)
        if not sel.any():
            continue
        rep[key]['by_latitude_band'].append({
            'band': name, 'lat_range': [lo, hi], 'n_cells': int(sel.sum()),
            'wtd_mean_before': float(a['wtd'][sel].mean()),
            'wtd_mean_after': float(b['wtd'][sel].mean()),
            'd_wtd_mean': float(d_wtd[sel].mean()),
            'd_wtd_p50': float(np.nanpercentile(d_wtd[sel], 50)),
            'd_wtd_p95': float(np.nanpercentile(d_wtd[sel], 95)),
        })

    if args.recharge_pair:
        rold, rnew = args.recharge_pair.split('=', 1)
        ra = xr.open_dataset(rold)[args.recharge_var].squeeze(drop=True).values.astype(np.float64)
        rb = xr.open_dataset(rnew)[args.recharge_var].squeeze(drop=True).values.astype(np.float64)
        dr = rb - ra
        bins = [(-1e9, -400), (-400, -200), (-200, -100), (-100, -50),
                (-50, -10), (-10, 10), (10, 1e9)]
        rows = []
        for lo, hi in bins:
            sel = ok & (dr > lo) & (dr <= hi)
            if not sel.any():
                continue
            rows.append({'d_recharge_mm_yr_gt': None if lo < -1e8 else lo,
                         'd_recharge_mm_yr_le': None if hi > 1e8 else hi,
                         'n_cells': int(sel.sum()),
                         'd_wtd_mean': float(d_wtd[sel].mean()),
                         'd_wtd_p50': float(np.nanpercentile(d_wtd[sel], 50)),
                         'd_wtd_p95': float(np.nanpercentile(d_wtd[sel], 95))})
        rep[key]['by_recharge_change'] = rows

    jp = os.path.join(args.outdir, '%s.json' % args.tag)
    with open(jp, 'w') as fh:
        json.dump(rep, fh, indent=2)
    print('JSON ->', jp, flush=True)

    figs = {}
    if not args.no_figures:
        pre = os.path.join(args.outdir, args.tag)
        for r, suffix in ((a, 'before'), (b, 'after')):
            figs[suffix] = global_map(
                np.where(ok, r['wtd'], np.nan), lat, lon,
                'Water table depth — %s' % r['label'],
                '%s_wtd_%s.png' % (pre, suffix), 'log', 'm below land surface')
        figs['difference'] = global_map(
            d_wtd, lat, lon,
            'Water table depth: %s minus %s (positive = deeper)' % (b['label'], a['label']),
            '%s_wtd_diff.png' % pre, 'diverging', 'm')
        figs['head_difference'] = global_map(
            d_h1, lat, lon,
            'Top-layer head: %s minus %s' % (b['label'], a['label']),
            '%s_head_diff.png' % pre, 'diverging', 'm')
    rep['figures'] = figs
    with open(jp, 'w') as fh:
        json.dump(rep, fh, indent=2)

    L = ['# Steady-state head comparison — %s vs %s' % (a['label'], b['label']), '',
         'Generated %s by `%s`. %s cells on the active domain.'
         % (rep['created_utc'], rep['script'], f(rep['n_cells_compared'])), '',
         '## Inputs each run read', '',
         md_table(['run', 'RECHARGE_INPUT', 'DISCHARGE_INPUT', 'BANKFULL_DISCHARGE_INPUT'],
                  [[r['label']] + [os.path.basename(rep['runs'][r['label']]['inputs'].get(k, '-'))
                                   for k in ('RECHARGE_INPUT', 'DISCHARGE_INPUT',
                                             'BANKFULL_DISCHARGE_INPUT')] for r in (a, b)]), '',
         '## Fields', '',
         md_table(['run', 'field', 'min', 'p5', 'p50', 'p95', 'max', 'mean', 'area-wtd mean'],
                  [[r['label'], lab] + [f(rep['fields'][r['label']][k][s])
                                        for s in ('min', 'p05', 'p50', 'p95', 'max', 'mean')]
                   + [f(rep['fields'][r['label']]['area_weighted_mean_wtd_m']) if k == 'water_table_depth_m' else '-']
                   for r in (a, b)
                   for k, lab in (('head_top_layer_m', 'head, top layer [m]'),
                                  ('water_table_depth_m', 'water table depth [m]'))]), '',
         '## Difference (%s minus %s)' % (b['label'], a['label']), '',
         md_table(['field', 'mean', 'p5', 'p25', 'p50', 'p75', 'p95', 'min', 'max'],
                  [[lab] + [f(rep[key][k][s]) for s in ('mean', 'p05', 'p25', 'p50', 'p75', 'p95', 'min', 'max')]
                   for k, lab in (('head_top_layer_m', 'head, top layer [m]'),
                                  ('water_table_depth_m', 'water table depth [m]'))]), '',
         md_table(['how many cells', 'count'],
                  [['water table deeper (> 0.01 m)', f(rep[key]['n_deeper_gt_0p01m'])],
                   ['water table shallower (> 0.01 m)', f(rep[key]['n_shallower_gt_0p01m'])],
                   ['|change| > 1 m', '%s (%s %%)' % (f(rep[key]['n_abs_gt_1m']),
                                                      f(rep[key]['pct_abs_gt_1m'], 1))],
                   ['|change| > 10 m', f(rep[key]['n_abs_gt_10m'])],
                   ['|change| > 100 m', f(rep[key]['n_abs_gt_100m'])]]), '',
         '## Pathological cells', '',
         md_table(['quantity'] + [r['label'] for r in (a, b)],
                  [[k] + [f(rep['pathologies'][r['label']][k]) for r in (a, b)]
                   for k in ('n_head_above_surface', 'n_wtd_lt_1m', 'n_wtd_gt_100m',
                             'n_wtd_gt_500m', 'n_wtd_lt_-100m')]), '',
         '## By latitude band', '',
         md_table(['band', 'cells', 'wtd mean before', 'wtd mean after', 'mean change', 'p50', 'p95'],
                  [[e['band'], f(e['n_cells']), f(e['wtd_mean_before']), f(e['wtd_mean_after']),
                    f(e['d_wtd_mean']), f(e['d_wtd_p50']), f(e['d_wtd_p95'])]
                   for e in rep[key]['by_latitude_band']]), '']
    if 'by_recharge_change' in rep[key]:
        L += ['## By how much the recharge changed', '',
              md_table(['recharge change (mm/yr)', 'cells', 'mean wtd change', 'p50', 'p95'],
                       [['%s .. %s' % ('-inf' if e['d_recharge_mm_yr_gt'] is None else f(e['d_recharge_mm_yr_gt'], 0),
                                       '+inf' if e['d_recharge_mm_yr_le'] is None else f(e['d_recharge_mm_yr_le'], 0)),
                         f(e['n_cells']), f(e['d_wtd_mean']), f(e['d_wtd_p50']), f(e['d_wtd_p95'])]
                        for e in rep[key]['by_recharge_change']]), '']
    if figs:
        L += ['## Figures', ''] + ['- %s: `%s`' % (k, os.path.basename(v)) for k, v in figs.items() if v] + ['']
    mp = os.path.join(args.outdir, '%s.md' % args.tag)
    with open(mp, 'w') as fh:
        fh.write('\n'.join(L))
    print('markdown ->', mp, flush=True)


if __name__ == '__main__':
    main()
