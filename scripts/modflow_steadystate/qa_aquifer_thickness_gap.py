#!/usr/bin/env python
"""Where the MODFLOW steady state has no aquifer thickness, and what water
tables those cells produce.

`build_dis` replaces a missing or negative aquifer thickness with a uniform
AQDEPTH_DEFAULT (200 m). That is a documented fallback, not a failure, but it
covers a large fraction of the active domain, and with `--icelltype 0` the
head may sink arbitrarily far below the aquifer bottom without the cell
dewatering. A cell can therefore report a "water table depth" many times its
own aquifer thickness -- a number produced by the confined formulation, not a
water table.

This script locates those cells and quantifies what they do to the head
statistics, so a global mean can be quoted with the caveat attached rather
than without it.

Produces, for each run given:
  <tag>_gap_where.png        where the fallback applies, and the thickness
                             where it does not
  <tag>_gap_wtd.png          water table depth split by the two groups, on one
                             colour scale, plus head-below-aquifer-bottom
  <tag>_gap_distributions.png  cumulative distributions and elevation
  <tag>_gap.json / .md       the numbers behind all of it

Usage example:
    python qa_aquifer_thickness_gap.py \
        --run gv2=/path/10mf_ss_rebuild:gv2 \
        --run gv2p41=/path/10mf_ss_rebuild:gv2p41 \
        --domain /path/vic_global_5min_domain_nogl.nc \
        --mf-input /path/07mf_input \
        --outdir /path/qa --tag aquifer_gap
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
from matplotlib.colors import LogNorm, ListedColormap, BoundaryNorm  # noqa: E402

# Must match mf6_steady_state.py
AQDEPTH_DEFAULT = 200.0
TOP_LAYER_FRACTION = 0.1

LAT_BANDS = [(-56.0, -23.5, 'S extratropics'), (-23.5, 23.5, 'tropics'),
             (23.5, 50.0, 'N subtropics'), (50.0, 66.5, 'N midlatitudes'),
             (66.5, 84.0, 'Arctic')]
REGIONS = {  # lat0, lat1, lon0, lon1
    'Sahara':          (15.0, 32.0, -15.0, 32.0),
    'Arabian Pen.':    (13.0, 32.0, 34.0, 60.0),
    'Tibet/Tarim':     (27.0, 45.0, 70.0, 105.0),
    'Andes':           (-40.0, 10.0, -80.0, -62.0),
    'Rockies/SW US':   (30.0, 55.0, -125.0, -100.0),
    'E Africa rift':   (-15.0, 18.0, 28.0, 48.0),
    'Amazon basin':    (-15.0, 5.0, -75.0, -50.0),
    'NW Europe':       (45.0, 60.0, -10.0, 20.0),
}


def parse_args():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--run', action='append', required=True, metavar='LABEL=DIR:TAG')
    p.add_argument('--domain', required=True)
    p.add_argument('--mf-input', required=True, help='07mf_input directory')
    p.add_argument('--outdir', required=True)
    p.add_argument('--tag', default='aquifer_gap')
    p.add_argument('--figure-run', default=None,
                   help='Which run the maps are drawn from (default: the last one)')
    return p.parse_args()


def load_run(spec):
    label, rest = spec.split('=', 1)
    d, tag = rest.rsplit(':', 1)
    w = xr.open_dataset(os.path.join(d, 'mf_ss_%s_wtd.nc' % tag))
    return {'label': label, 'tag': tag, 'wtd': w['wtd'].values.astype(np.float64)}


def base_map(ax):
    try:
        ax.coastlines(resolution='110m', linewidth=0.4, color='0.35')
    except Exception as exc:
        print('coastlines unavailable (%s)' % exc)
    ax.set_global()


def stats(v):
    v = v[np.isfinite(v)]
    if v.size == 0:
        return None
    return {'n': int(v.size), 'min': float(v.min()), 'p05': float(np.percentile(v, 5)),
            'p25': float(np.percentile(v, 25)), 'p50': float(np.percentile(v, 50)),
            'p75': float(np.percentile(v, 75)), 'p95': float(np.percentile(v, 95)),
            'p99': float(np.percentile(v, 99)), 'max': float(v.max()),
            'mean': float(v.mean())}


def fmt(x, n=2):
    if x is None:
        return '-'
    if isinstance(x, int):
        return '{:,}'.format(x)
    if not np.isfinite(x):
        return 'nan'
    return '{:,.{}f}'.format(x, n)


def md_table(headers, rows):
    return '\n'.join(['| ' + ' | '.join(headers) + ' |',
                      '| ' + ' | '.join(['---'] * len(headers)) + ' |']
                     + ['| ' + ' | '.join(r) + ' |' for r in rows])


def main():
    args = parse_args()
    os.makedirs(args.outdir, exist_ok=True)
    import cartopy.crs as ccrs

    dom = xr.open_dataset(args.domain)
    lat, lon = dom['lat'].values, dom['lon'].values
    land = dom['mask'].values == 1
    area = dom['area'].values.astype(np.float64)

    raw = xr.open_dataset(os.path.join(args.mf_input, 'aqdepth_ini_oc.nc'))['Band1'].values.astype(np.float64)
    dem = xr.open_dataset(os.path.join(args.mf_input, 'dem_ini_oc.nc'))['elev'].values.astype(np.float64)
    missing = np.isnan(raw)
    negative = ~missing & (raw < 0)
    fallback = land & (missing | negative)          # exactly build_dis's condition
    defined = land & ~fallback
    aq_eff = np.where(missing | negative, AQDEPTH_DEFAULT, raw)

    runs = [load_run(s) for s in args.run]
    pre = os.path.join(args.outdir, args.tag)
    rep = {'script': os.path.basename(__file__),
           'created_utc': datetime.now(timezone.utc).isoformat(),
           'aqdepth_default_m': AQDEPTH_DEFAULT,
           'source': os.path.join(args.mf_input, 'aqdepth_ini_oc.nc'),
           'domain': args.domain,
           'coverage': {
               'n_active_land': int(land.sum()),
               'n_fallback': int(fallback.sum()),
               'n_missing_nan': int((land & missing).sum()),
               'n_negative': int((land & negative).sum()),
               'pct_fallback': float(100.0 * fallback.sum() / land.sum()),
               'pct_area_fallback': float(100.0 * area[fallback].sum() / area[land].sum()),
               'n_defined': int(defined.sum()),
               'aqdepth_defined_stats_m': stats(raw[defined]),
           },
           'elevation_m': {'fallback': stats(dem[fallback]), 'defined': stats(dem[defined])},
           'by_latitude_band': [], 'by_region': [], 'runs': {}}

    for lo, hi, name in LAT_BANDS:
        l2 = np.repeat(lat[:, None], land.shape[1], axis=1)
        b = land & (l2 >= lo) & (l2 < hi)
        if not b.any():
            continue
        rep['by_latitude_band'].append(
            {'band': name, 'n_active': int(b.sum()), 'n_fallback': int((b & fallback).sum()),
             'pct_fallback': float(100.0 * (b & fallback).sum() / b.sum())})
    for name, (la0, la1, lo0, lo1) in REGIONS.items():
        i = np.where((lat >= la0) & (lat <= la1))[0]
        j = np.where((lon >= lo0) & (lon <= lo1))[0]
        box = np.zeros_like(land)
        box[np.ix_(i, j)] = True
        b = land & box
        if not b.any():
            continue
        rep['by_region'].append(
            {'region': name, 'n_active': int(b.sum()), 'n_fallback': int((b & fallback).sum()),
             'pct_fallback': float(100.0 * (b & fallback).sum() / b.sum())})

    for r in runs:
        wtd = r['wtd']
        ok = land & np.isfinite(wtd)
        below = ok & (wtd > aq_eff)          # head sits below the aquifer bottom
        rep['runs'][r['label']] = {
            'tag': r['tag'],
            'wtd_fallback_m': stats(np.where(ok & fallback, wtd, np.nan)),
            'wtd_defined_m': stats(np.where(ok & defined, wtd, np.nan)),
            'wtd_all_m': stats(np.where(ok, wtd, np.nan)),
            'area_weighted_mean_wtd_all': float(np.sum(wtd[ok] * area[ok]) / np.sum(area[ok])),
            'area_weighted_mean_wtd_defined': float(
                np.sum(wtd[ok & defined] * area[ok & defined]) / np.sum(area[ok & defined])),
            'n_head_below_aquifer_bottom': int(below.sum()),
            'pct_head_below_aquifer_bottom': float(100.0 * below.sum() / ok.sum()),
            'n_below_in_fallback': int((below & fallback).sum()),
            'n_below_in_defined': int((below & defined).sum()),
            'pct_of_fallback_below': float(100.0 * (below & fallback).sum() / max((ok & fallback).sum(), 1)),
            'pct_of_defined_below': float(100.0 * (below & defined).sum() / max((ok & defined).sum(), 1)),
            'n_wtd_gt_500m_fallback': int(np.sum(ok & fallback & (wtd > 500))),
            'n_wtd_gt_500m_defined': int(np.sum(ok & defined & (wtd > 500))),
        }

    fr = args.figure_run or runs[-1]['label']
    rf = next(r for r in runs if r['label'] == fr)
    wtd = rf['wtd']
    ok = land & np.isfinite(wtd)

    # ---- figure 1: where -------------------------------------------------
    fig = plt.figure(figsize=(15, 9))
    ax = fig.add_subplot(2, 1, 1, projection=ccrs.PlateCarree())
    cat = np.full(land.shape, np.nan)
    cat[defined] = 0
    cat[fallback] = 1
    cmap = ListedColormap(['#c8d8e8', '#c0392b'])
    ax.pcolormesh(lon, lat, cat, cmap=cmap, norm=BoundaryNorm([-0.5, 0.5, 1.5], 2),
                  transform=ccrs.PlateCarree(), shading='auto')
    base_map(ax)
    ax.set_title('Aquifer thickness in aqdepth_ini_oc.nc: red = missing, falls back to a '
                 'uniform %g m (%s cells, %.1f %% of the active domain)'
                 % (AQDEPTH_DEFAULT, fmt(int(fallback.sum())),
                    rep['coverage']['pct_fallback']), fontsize=11)
    handles = [plt.Rectangle((0, 0), 1, 1, fc='#c8d8e8'), plt.Rectangle((0, 0), 1, 1, fc='#c0392b')]
    ax.legend(handles, ['thickness defined (%s)' % fmt(int(defined.sum())),
                        'missing -> %g m default (%s)' % (AQDEPTH_DEFAULT, fmt(int(fallback.sum())))],
              loc='lower left', fontsize=9, framealpha=0.9)

    ax = fig.add_subplot(2, 1, 2, projection=ccrs.PlateCarree())
    v = np.where(defined, raw, np.nan)
    f = v[np.isfinite(v) & (v > 0)]
    m = ax.pcolormesh(lon, lat, np.where(v > 0, v, np.nan), cmap='YlGnBu',
                      norm=LogNorm(vmin=max(np.percentile(f, 1), 1.0),
                                   vmax=np.percentile(f, 99)),
                      transform=ccrs.PlateCarree(), shading='auto')
    base_map(ax)
    ax.set_title('Aquifer thickness where it is defined [m] — median %s m, the %g m default '
                 'sits at the %.0fth percentile of it'
                 % (fmt(rep['coverage']['aqdepth_defined_stats_m']['p50'], 0), AQDEPTH_DEFAULT,
                    100.0 * np.mean(raw[defined] < AQDEPTH_DEFAULT)), fontsize=11)
    cb = fig.colorbar(m, ax=ax, orientation='vertical', shrink=0.85, pad=0.02, extend='both')
    cb.set_label('m')
    fig.tight_layout()
    p1 = pre + '_where.png'
    fig.savefig(p1, dpi=125, bbox_inches='tight')
    plt.close(fig)
    print('figure ->', p1, flush=True)

    # ---- figure 2: what water tables they produce ------------------------
    fig = plt.figure(figsize=(15, 13))
    finite = wtd[ok & (wtd > 0)]
    norm = LogNorm(vmin=1.0, vmax=float(np.percentile(finite, 99.9)))
    for k, (sel, ttl) in enumerate([
            (defined, 'Water table depth where the aquifer thickness IS defined  (%s cells)'
             % fmt(int((ok & defined).sum()))),
            (fallback, 'Water table depth on the %g m fallback cells  (%s cells)'
             % (AQDEPTH_DEFAULT, fmt(int((ok & fallback).sum()))))]):
        ax = fig.add_subplot(3, 1, k + 1, projection=ccrs.PlateCarree())
        v = np.where(ok & sel & (wtd > 0), wtd, np.nan)
        m = ax.pcolormesh(lon, lat, v, cmap='viridis_r', norm=norm,
                          transform=ccrs.PlateCarree(), shading='auto')
        base_map(ax)
        s = rep['runs'][fr]['wtd_defined_m'] if k == 0 else rep['runs'][fr]['wtd_fallback_m']
        ax.set_title('%s — %s\nmedian %s m, p95 %s m, max %s m   (both panels share one scale)'
                     % (ttl, fr, fmt(s['p50'], 1), fmt(s['p95'], 1), fmt(s['max'], 0)), fontsize=11)
        # One colour bar per panel. A bar shared across GeoAxes is placed by
        # tight_layout on top of the maps instead of beside them.
        cb = fig.colorbar(m, ax=ax, orientation='vertical', shrink=0.9, pad=0.02,
                          extend='both')
        cb.set_label('m below land surface (log)')

    ax = fig.add_subplot(3, 1, 3, projection=ccrs.PlateCarree())
    with np.errstate(invalid='ignore', divide='ignore'):
        ratio = np.where(ok, wtd / aq_eff, np.nan)
    m2 = ax.pcolormesh(lon, lat, np.where(ratio > 0, ratio, np.nan), cmap='inferno_r',
                       norm=LogNorm(vmin=0.01, vmax=20.0),
                       transform=ccrs.PlateCarree(), shading='auto')
    base_map(ax)
    rr = rep['runs'][fr]
    ax.set_title('Water table depth divided by the aquifer thickness the model used — '
                 '> 1 means the head sits BELOW the aquifer bottom\n'
                 '%s cells (%.1f %% of the domain): %s of them on fallback cells (%.1f %% of that group), '
                 '%s where the thickness is real (%.1f %%)'
                 % (fmt(rr['n_head_below_aquifer_bottom']), rr['pct_head_below_aquifer_bottom'],
                    fmt(rr['n_below_in_fallback']), rr['pct_of_fallback_below'],
                    fmt(rr['n_below_in_defined']), rr['pct_of_defined_below']), fontsize=11)
    cb = fig.colorbar(m2, ax=ax, orientation='vertical', shrink=0.85, pad=0.02, extend='both')
    cb.set_label('WTD / aquifer thickness (log)')
    fig.tight_layout()
    p2 = pre + '_wtd.png'
    fig.savefig(p2, dpi=125, bbox_inches='tight')
    plt.close(fig)
    print('figure ->', p2, flush=True)

    # ---- figure 3: distributions ----------------------------------------
    fig, axes = plt.subplots(1, 3, figsize=(17, 5))
    ax = axes[0]
    for sel, lab, c in ((defined, 'thickness defined', '#2c7fb8'),
                        (fallback, '%g m fallback' % AQDEPTH_DEFAULT, '#c0392b')):
        v = np.sort(wtd[ok & sel])
        ax.plot(v, np.linspace(0, 100, v.size), color=c, lw=1.8, label=lab)
    ax.axvline(AQDEPTH_DEFAULT, color='0.4', ls='--', lw=1,
               label='%g m default thickness' % AQDEPTH_DEFAULT)
    ax.set_xscale('symlog', linthresh=1.0)
    ax.set_xlabel('water table depth [m]'); ax.set_ylabel('cumulative % of cells')
    ax.set_title('Water table depth, %s' % fr, fontsize=10)
    ax.legend(fontsize=8); ax.grid(alpha=0.3)

    ax = axes[1]
    for sel, lab, c in ((defined, 'thickness defined', '#2c7fb8'),
                        (fallback, '%g m fallback' % AQDEPTH_DEFAULT, '#c0392b')):
        v = dem[land & sel]
        v = v[np.isfinite(v)]
        ax.hist(v, bins=np.linspace(-100, 5000, 80), histtype='step', lw=1.8,
                color=c, density=True, label=lab)
    ax.set_xlabel('surface elevation [m]'); ax.set_ylabel('density')
    ax.set_title('Where they sit in the terrain', fontsize=10)
    ax.legend(fontsize=8); ax.grid(alpha=0.3)

    ax = axes[2]
    names = [e['region'] for e in rep['by_region']]
    vals = [e['pct_fallback'] for e in rep['by_region']]
    order = np.argsort(vals)
    ax.barh([names[i] for i in order], [vals[i] for i in order], color='#c0392b')
    ax.axvline(rep['coverage']['pct_fallback'], color='0.3', ls='--', lw=1,
               label='global %.1f %%' % rep['coverage']['pct_fallback'])
    ax.set_xlabel('% of active cells on the fallback thickness')
    ax.set_title('By region', fontsize=10)
    ax.legend(fontsize=8); ax.grid(alpha=0.3, axis='x')
    fig.tight_layout()
    p3 = pre + '_distributions.png'
    fig.savefig(p3, dpi=125, bbox_inches='tight')
    plt.close(fig)
    print('figure ->', p3, flush=True)

    rep['figures'] = {'where': p1, 'wtd': p2, 'distributions': p3, 'drawn_from': fr}
    jp = pre + '.json'
    with open(jp, 'w') as fh:
        json.dump(rep, fh, indent=2)
    print('JSON ->', jp, flush=True)

    c = rep['coverage']
    L = ['# Aquifer thickness gap in the MODFLOW steady state', '',
         'Generated %s by `%s`. Source `%s`.' % (rep['created_utc'], rep['script'], rep['source']), '',
         '`build_dis` replaces a missing or negative aquifer thickness with a uniform '
         '%g m. With `--icelltype 0` the head may sink arbitrarily below the aquifer '
         'bottom without the cell dewatering, so on these cells a reported "water table '
         'depth" can be many times the thickness the model gave them.' % AQDEPTH_DEFAULT, '',
         '## Coverage', '',
         md_table(['quantity', 'value'], [
             ['active land cells', fmt(c['n_active_land'])],
             ['on the fallback thickness', '%s (%s %% of cells, %s %% of area)'
              % (fmt(c['n_fallback']), fmt(c['pct_fallback'], 1), fmt(c['pct_area_fallback'], 1))],
             ['  of which NaN', fmt(c['n_missing_nan'])],
             ['  of which negative', fmt(c['n_negative'])],
             ['thickness defined', fmt(c['n_defined'])],
             ['defined thickness p5 / p50 / p95', '%s / %s / %s m'
              % (fmt(c['aqdepth_defined_stats_m']['p05'], 0), fmt(c['aqdepth_defined_stats_m']['p50'], 0),
                 fmt(c['aqdepth_defined_stats_m']['p95'], 0))],
             ['surface elevation, fallback cells (p50)', '%s m' % fmt(rep['elevation_m']['fallback']['p50'], 0)],
             ['surface elevation, defined cells (p50)', '%s m' % fmt(rep['elevation_m']['defined']['p50'], 0)],
         ]), '',
         '## By region', '',
         md_table(['region', 'active cells', 'on fallback', '%'],
                  [[e['region'], fmt(e['n_active']), fmt(e['n_fallback']), fmt(e['pct_fallback'], 1)]
                   for e in sorted(rep['by_region'], key=lambda x: -x['pct_fallback'])]), '',
         '## By latitude band', '',
         md_table(['band', 'active cells', 'on fallback', '%'],
                  [[e['band'], fmt(e['n_active']), fmt(e['n_fallback']), fmt(e['pct_fallback'], 1)]
                   for e in rep['by_latitude_band']]), '',
         '## What water tables the two groups produce', '']
    rows = []
    for lab, rr in rep['runs'].items():
        for key, grp in (('wtd_defined_m', 'thickness defined'),
                         ('wtd_fallback_m', '%g m fallback' % AQDEPTH_DEFAULT),
                         ('wtd_all_m', 'all active land')):
            s = rr[key]
            rows.append([lab, grp, fmt(s['n']), fmt(s['p05'], 1), fmt(s['p50'], 1),
                         fmt(s['p95'], 1), fmt(s['p99'], 1), fmt(s['max'], 0), fmt(s['mean'], 1)])
    L += [md_table(['run', 'group', 'cells', 'p5', 'p50', 'p95', 'p99', 'max', 'mean'], rows), '',
          '## Heads below the aquifer bottom', '',
          'A cell whose water table depth exceeds the thickness the model gave it has its '
          'head below the aquifer bottom. Under the confined formulation that is legal '
          'arithmetic and meaningless hydrology.', '',
          md_table(['run', 'cells', '% of domain', 'on fallback cells', '% of that group',
                    'where thickness is real', '% of that group'],
                   [[lab, fmt(rr['n_head_below_aquifer_bottom']),
                     fmt(rr['pct_head_below_aquifer_bottom'], 1), fmt(rr['n_below_in_fallback']),
                     fmt(rr['pct_of_fallback_below'], 1), fmt(rr['n_below_in_defined']),
                     fmt(rr['pct_of_defined_below'], 1)] for lab, rr in rep['runs'].items()]), '',
          '## Mean water table depth, with and without the fallback cells', '',
          md_table(['run', 'area-weighted mean, all cells', 'area-weighted mean, defined only'],
                   [[lab, '%s m' % fmt(rr['area_weighted_mean_wtd_all'], 2),
                     '%s m' % fmt(rr['area_weighted_mean_wtd_defined'], 2)]
                    for lab, rr in rep['runs'].items()]), '',
          '## Figures', '',
          '- `%s` — where the fallback applies, and the thickness where it does not' % os.path.basename(p1),
          '- `%s` — water table depth by group, and head below the aquifer bottom' % os.path.basename(p2),
          '- `%s` — cumulative distributions, terrain, and the regional breakdown' % os.path.basename(p3),
          '', 'Maps drawn from `%s`.' % fr, '']
    mp = pre + '.md'
    with open(mp, 'w') as fh:
        fh.write('\n'.join(L))
    print('markdown ->', mp, flush=True)


if __name__ == '__main__':
    main()
