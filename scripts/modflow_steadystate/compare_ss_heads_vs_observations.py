#!/usr/bin/env python
"""Compare MODFLOW steady-state water tables with observed well depths.

Reads an annual depth-to-water table (StnID, Lat, Lon, IntegerYear,
DepthToWater_m) and benchmarks one or more steady-state runs against it.

What this is, and what it is not
-------------------------------
It is a test of RELATIVE improvement between runs. It is not a validation, and
the absolute bias should not be read as model error, for four reasons that all
push the same way and none of which this script can remove:

* The steady state is a NATURAL-condition model with no abstraction. Wells in
  pumped aquifers sit far below their natural water table, so the model is
  expected to be shallower than the observations wherever pumping matters.
* A 5 arcmin cell is ~9 km across and the model returns one water table for
  it. Wells are not sited at random inside a cell -- they cluster in valleys
  and on plains, where the real water table is shallower than the cell mean.
* Jasechko-style compilations mix unconfined water-table wells with wells
  screened in confined aquifers, which measure a potentiometric head rather
  than a water table.
* Monitoring density is wildly uneven; one country can dominate a global
  score. Everything here is therefore aggregated to the model grid first --
  one number per cell, never one per well -- and reported by region as well as
  globally.

Where the aquifer thickness is missing the model falls back to a uniform
thickness and, under a confined formulation, can put the head below the
aquifer bottom; those cells are reported separately because their "water
table" is not one.

Usage example:
    python compare_ss_heads_vs_observations.py \
        --observations /path/AnnualDepthToGroundwater.csv \
        --run gv2=/path/10mf_ss_rebuild:gv2 \
        --run gv2p41=/path/10mf_ss_rebuild:gv2p41 \
        --domain /path/vic_global_5min_domain_nogl.nc \
        --mf-input /path/07mf_input \
        --year-start 1979 --year-end 2019 \
        --outdir /path/qa --tag obs_benchmark
"""

import argparse
import json
import os
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import xarray as xr

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt                                   # noqa: E402
from matplotlib.colors import LogNorm, TwoSlopeNorm                # noqa: E402

AQDEPTH_DEFAULT = 200.0     # must match mf6_steady_state.py

# Boxes, and deliberately non-overlapping: an earlier version had the US and
# Canada boxes share 42-50 N, so cells there were counted in both.
REGIONS = {
    'United States':   (24.0, 49.0, -125.0, -66.0),
    'Canada':          (49.0, 70.0, -141.0, -52.0),
    'W + C Europe':    (42.0, 60.0, -10.0, 25.0),
    'E Europe/Russia': (44.0, 70.0, 25.001, 60.0),
    'S Asia':          (6.0, 35.0, 66.0, 92.0),
    'E Asia':          (20.0, 50.0, 100.0, 145.0),
    'Australia':       (-44.0, -10.0, 112.0, 154.0),
    'S America':       (-45.0, 13.0, -82.0, -34.0),
    'Africa':          (-35.0, 37.0, -18.0, 52.0),
}
DEPTH_CLASSES = [(-1e9, 0.0), (0.0, 2.0), (2.0, 5.0), (5.0, 10.0), (10.0, 25.0),
                 (25.0, 50.0), (50.0, 100.0), (100.0, 1e9)]


def parse_args():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--observations', required=True)
    p.add_argument('--run', action='append', required=True, metavar='LABEL=DIR:TAG')
    p.add_argument('--domain', required=True)
    p.add_argument('--mf-input', default=None,
                   help='07mf_input directory; enables the aquifer-thickness split')
    p.add_argument('--col-station', default='StnID')
    p.add_argument('--col-lat', default='Lat')
    p.add_argument('--col-lon', default='Lon')
    p.add_argument('--col-year', default='IntegerYear')
    p.add_argument('--col-depth', default='DepthToWater_m')
    p.add_argument('--year-start', type=int, default=1979)
    p.add_argument('--year-end', type=int, default=2019)
    p.add_argument('--min-stations', type=int, default=1,
                   help='Minimum stations in a cell for it to enter the comparison')
    p.add_argument('--outdir', required=True)
    p.add_argument('--tag', default='obs_benchmark')
    p.add_argument('--no-figures', action='store_true')
    return p.parse_args()


def load_run(spec, d_expected):
    label, rest = spec.split('=', 1)
    d, tag = rest.rsplit(':', 1)
    w = xr.open_dataset(os.path.join(d, 'mf_ss_%s_wtd.nc' % tag))
    v = w['wtd'].values.astype(np.float64)
    if v.shape != d_expected:
        raise SystemExit('ERROR: %s is %s, domain is %s' % (label, v.shape, d_expected))
    return {'label': label, 'dir': d, 'tag': tag, 'wtd': v}


def skill(model, obs):
    """Paired-cell skill scores. Both arrays are one value per grid cell."""
    d = model - obs
    ad = np.abs(d)
    out = {
        'n_cells': int(d.size),
        'bias_mean': float(d.mean()), 'bias_median': float(np.median(d)),
        'mae': float(ad.mean()), 'medae': float(np.median(ad)),
        'rmse': float(np.sqrt((d ** 2).mean())),
        'p05_diff': float(np.percentile(d, 5)), 'p95_diff': float(np.percentile(d, 95)),
        'pct_within_2m': float(100.0 * (ad <= 2).mean()),
        'pct_within_5m': float(100.0 * (ad <= 5).mean()),
        'pct_within_10m': float(100.0 * (ad <= 10).mean()),
        'pct_within_25m': float(100.0 * (ad <= 25).mean()),
        'pct_model_deeper': float(100.0 * (d > 0).mean()),
    }
    if d.size > 2:
        out['pearson_r'] = float(np.corrcoef(model, obs)[0, 1])
        rm = pd.Series(model).rank().values
        ro = pd.Series(obs).rank().values
        out['spearman_r'] = float(np.corrcoef(rm, ro)[0, 1])
        pos = (model > 0) & (obs > 0)
        if pos.sum() > 2:
            out['pearson_r_log10'] = float(np.corrcoef(np.log10(model[pos]),
                                                       np.log10(obs[pos]))[0, 1])
            out['n_cells_log'] = int(pos.sum())
    return out


def fmt(x, n=2):
    if x is None:
        return '-'
    if isinstance(x, (int, np.integer)):
        return '{:,}'.format(int(x))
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

    dom = xr.open_dataset(args.domain)
    lat, lon = dom['lat'].values, dom['lon'].values
    land = dom['mask'].values == 1
    shape = land.shape
    dlat = float(lat[1] - lat[0])
    dlon = float(lon[1] - lon[0])

    runs = [load_run(s, shape) for s in args.run]

    fallback = None
    if args.mf_input:
        aq = xr.open_dataset(os.path.join(args.mf_input, 'aqdepth_ini_oc.nc'))['Band1'].values.astype(np.float64)
        fallback = land & (np.isnan(aq) | (aq < 0))

    print('reading %s ...' % args.observations, flush=True)
    df = pd.read_csv(args.observations,
                     usecols=[args.col_station, args.col_lat, args.col_lon,
                              args.col_year, args.col_depth])
    df = df.rename(columns={args.col_station: 'stn', args.col_lat: 'lat',
                            args.col_lon: 'lon', args.col_year: 'year',
                            args.col_depth: 'depth'})
    n_all = len(df)
    df = df[(df.year >= args.year_start) & (df.year <= args.year_end)]
    df = df.dropna(subset=['lat', 'lon', 'depth'])
    n_period = len(df)

    # One value per station first, so a well logged for forty years does not
    # outvote forty wells logged once.
    stn = df.groupby('stn').agg(lat=('lat', 'first'), lon=('lon', 'first'),
                                depth=('depth', 'median'), n_years=('depth', 'size'))
    n_stations = len(stn)

    i = np.floor((stn.lat.values - (lat[0] - dlat / 2.0)) / dlat).astype(int)
    j = np.floor((stn.lon.values - (lon[0] - dlon / 2.0)) / dlon).astype(int)
    inside = (i >= 0) & (i < shape[0]) & (j >= 0) & (j < shape[1])
    stn = stn[inside]
    i, j = i[inside], j[inside]
    on_land = land[i, j]
    n_on_land = int(on_land.sum())
    stn, i, j = stn[on_land], i[on_land], j[on_land]

    # Then one value per grid cell, so monitoring density cannot set the score.
    cell = pd.DataFrame({'i': i, 'j': j, 'depth': stn.depth.values})
    grp = cell.groupby(['i', 'j']).agg(obs=('depth', 'median'), n_stn=('depth', 'size'))
    grp = grp[grp.n_stn >= args.min_stations]
    ci = grp.index.get_level_values('i').values
    cj = grp.index.get_level_values('j').values
    obs = grp.obs.values
    n_cells = len(obs)
    print('observations: %s rows -> %s in period -> %s stations -> %s cells'
          % (fmt(n_all), fmt(n_period), fmt(n_stations), fmt(n_cells)), flush=True)

    obs_grid = np.full(shape, np.nan)
    obs_grid[ci, cj] = obs
    cnt_grid = np.full(shape, np.nan)
    cnt_grid[ci, cj] = grp.n_stn.values

    rep = {'script': os.path.basename(__file__),
           'created_utc': datetime.now(timezone.utc).isoformat(),
           'observations': args.observations,
           'period': [args.year_start, args.year_end],
           'min_stations_per_cell': args.min_stations,
           'counts': {'rows_total': int(n_all), 'rows_in_period': int(n_period),
                      'stations_in_period': int(n_stations),
                      'stations_on_active_domain': int(n_on_land),
                      'cells_with_observations': int(n_cells),
                      'pct_of_domain_observed': float(100.0 * n_cells / land.sum())},
           'observed_depth_m': {
               'p05': float(np.percentile(obs, 5)), 'p50': float(np.median(obs)),
               'p95': float(np.percentile(obs, 95)), 'mean': float(obs.mean()),
               'min': float(obs.min()), 'max': float(obs.max()),
               'n_negative': int((obs < 0).sum())},
           'runs': {}}

    for r in runs:
        mod = r['wtd'][ci, cj]
        ok = np.isfinite(mod) & np.isfinite(obs)
        m, o = mod[ok], obs[ok]
        entry = {'tag': r['tag'], 'global': skill(m, o), 'by_region': [],
                 'by_observed_depth': []}
        if fallback is not None:
            fb = fallback[ci, cj][ok]
            entry['aquifer_thickness_defined'] = skill(m[~fb], o[~fb]) if (~fb).sum() > 2 else None
            entry['aquifer_thickness_fallback'] = skill(m[fb], o[fb]) if fb.sum() > 2 else None
        clat, clon = lat[ci][ok], lon[cj][ok]
        for name, (a0, a1, o0, o1) in REGIONS.items():
            sel = (clat >= a0) & (clat <= a1) & (clon >= o0) & (clon <= o1)
            if sel.sum() < 3:
                continue
            e = skill(m[sel], o[sel])
            e['region'] = name
            entry['by_region'].append(e)
        for lo, hi in DEPTH_CLASSES:
            sel = (o > lo) & (o <= hi)
            if sel.sum() < 3:
                continue
            e = skill(m[sel], o[sel])
            e['obs_gt'] = None if lo < -1e8 else lo
            e['obs_le'] = None if hi > 1e8 else hi
            entry['by_observed_depth'].append(e)
        rep['runs'][r['label']] = entry

    figs = {}
    if not args.no_figures:
        import cartopy.crs as ccrs
        pre = os.path.join(args.outdir, args.tag)

        fig = plt.figure(figsize=(13, 6.2))
        ax = plt.axes(projection=ccrs.PlateCarree())
        m = ax.pcolormesh(lon, lat, cnt_grid, cmap='plasma',
                          norm=LogNorm(vmin=1, vmax=max(np.nanmax(cnt_grid), 2)),
                          transform=ccrs.PlateCarree(), shading='auto')
        try:
            ax.coastlines(resolution='110m', linewidth=0.4, color='0.3')
        except Exception:
            pass
        ax.set_global()
        ax.set_title('Monitoring wells per 5 arcmin cell, %d-%d — %s cells hold %s stations '
                     '(%.2f %% of the active domain)'
                     % (args.year_start, args.year_end, fmt(n_cells), fmt(n_on_land),
                        rep['counts']['pct_of_domain_observed']), fontsize=11)
        cb = fig.colorbar(m, ax=ax, shrink=0.8, pad=0.02, extend='max')
        cb.set_label('stations per cell')
        fig.tight_layout()
        figs['coverage'] = pre + '_coverage.png'
        fig.savefig(figs['coverage'], dpi=130, bbox_inches='tight')
        plt.close(fig)

        fig, axes = plt.subplots(1, len(runs), figsize=(7.2 * len(runs), 6.4), squeeze=False)
        for ax, r in zip(axes[0], runs):
            mod = r['wtd'][ci, cj]
            ok = np.isfinite(mod) & (mod > 0) & (obs > 0)
            hb = ax.hexbin(obs[ok], mod[ok], gridsize=55, bins='log',
                           xscale='log', yscale='log', cmap='viridis', mincnt=1)
            lims = [0.05, 1000]
            ax.plot(lims, lims, 'r-', lw=1.2, label='1:1')
            ax.plot(lims, [l * 2 for l in lims], 'r--', lw=0.7, label='factor 2')
            ax.plot(lims, [l / 2 for l in lims], 'r--', lw=0.7)
            ax.set_xlim(lims); ax.set_ylim(lims)
            g = rep['runs'][r['label']]['global']
            ax.set_xlabel('observed depth to water [m]')
            ax.set_ylabel('modelled water table depth [m]')
            ax.set_title('%s — %s cells\nmedian bias %+.1f m, MedAE %.1f m, Spearman %.3f'
                         % (r['label'], fmt(g['n_cells']), g['bias_median'],
                            g['medae'], g['spearman_r']), fontsize=10)
            ax.legend(fontsize=8, loc='upper left')
            ax.grid(alpha=0.3)
            fig.colorbar(hb, ax=ax, shrink=0.85, label='cells')
        fig.tight_layout()
        figs['scatter'] = pre + '_scatter.png'
        fig.savefig(figs['scatter'], dpi=130, bbox_inches='tight')
        plt.close(fig)

        fig, axes = plt.subplots(len(runs), 1, figsize=(13, 6.2 * len(runs)),
                                 squeeze=False, subplot_kw={'projection': ccrs.PlateCarree()})
        for ax, r in zip(axes[:, 0], runs):
            bias = np.full(shape, np.nan)
            bias[ci, cj] = r['wtd'][ci, cj] - obs
            f = bias[np.isfinite(bias)]
            lim = float(np.percentile(np.abs(f), 95)) or 1.0
            m2 = ax.pcolormesh(lon, lat, bias, cmap='RdBu_r',
                               norm=TwoSlopeNorm(vmin=-lim, vcenter=0.0, vmax=lim),
                               transform=ccrs.PlateCarree(), shading='auto')
            try:
                ax.coastlines(resolution='110m', linewidth=0.4, color='0.3')
            except Exception:
                pass
            ax.set_global()
            g = rep['runs'][r['label']]['global']
            ax.set_title('%s minus observed [m] — positive = model too deep '
                         '(median %+.1f m over %s cells)'
                         % (r['label'], g['bias_median'], fmt(g['n_cells'])), fontsize=11)
            cb = fig.colorbar(m2, ax=ax, shrink=0.8, pad=0.02, extend='both')
            cb.set_label('m')
        fig.tight_layout()
        figs['bias_map'] = pre + '_bias_map.png'
        fig.savefig(figs['bias_map'], dpi=130, bbox_inches='tight')
        plt.close(fig)

        fig, ax = plt.subplots(figsize=(7.5, 5.5))
        v = np.sort(obs)
        ax.plot(v, np.linspace(0, 100, v.size), 'k-', lw=2.2, label='observed')
        for r in runs:
            mod = r['wtd'][ci, cj]
            mod = np.sort(mod[np.isfinite(mod)])
            ax.plot(mod, np.linspace(0, 100, mod.size), lw=1.8, label=r['label'])
        ax.set_xscale('symlog', linthresh=1.0)
        ax.set_xlabel('depth to water [m]'); ax.set_ylabel('cumulative % of cells')
        ax.set_title('Distribution over the %s observed cells' % fmt(n_cells), fontsize=11)
        ax.legend(fontsize=9); ax.grid(alpha=0.3)
        fig.tight_layout()
        figs['cdf'] = pre + '_cdf.png'
        fig.savefig(figs['cdf'], dpi=130, bbox_inches='tight')
        plt.close(fig)
        for k, v in figs.items():
            print('figure ->', v, flush=True)

    rep['figures'] = figs
    jp = os.path.join(args.outdir, '%s.json' % args.tag)
    with open(jp, 'w') as fh:
        json.dump(rep, fh, indent=2)
    print('JSON ->', jp, flush=True)

    c = rep['counts']
    labels = list(rep['runs'])
    L = ['# Steady-state water tables against observed well depths — %s' % args.tag, '',
         'Generated %s by `%s`.' % (rep['created_utc'], rep['script']), '',
         'Observations `%s`, %d-%d.' % (args.observations, args.year_start, args.year_end), '',
         '**This is a test of relative improvement between runs, not a validation.** The '
         'model has no abstraction, a 5 arcmin cell is ~9 km across while wells cluster in '
         'valleys, the compilation mixes water-table and confined wells, and monitoring '
         'density is extremely uneven. All four push the comparison the same way and none '
         'is removed here. Everything below is aggregated to one value per grid cell, never '
         'one per well.', '',
         '## What entered the comparison', '',
         md_table(['quantity', 'value'], [
             ['rows in the file', fmt(c['rows_total'])],
             ['rows in %d-%d' % (args.year_start, args.year_end), fmt(c['rows_in_period'])],
             ['stations (median over the period)', fmt(c['stations_in_period'])],
             ['stations on the active domain', fmt(c['stations_on_active_domain'])],
             ['grid cells with >= %d station(s)' % args.min_stations, fmt(c['cells_with_observations'])],
             ['share of the active domain observed', '%s %%' % fmt(c['pct_of_domain_observed'], 2)],
             ['observed depth p5 / p50 / p95', '%s / %s / %s m'
              % (fmt(rep['observed_depth_m']['p05'], 1), fmt(rep['observed_depth_m']['p50'], 1),
                 fmt(rep['observed_depth_m']['p95'], 1))],
             ['cells with a negative observed depth (artesian)', fmt(rep['observed_depth_m']['n_negative'])],
         ]), '',
         '## Global scores', '',
         md_table(['run', 'cells', 'median bias', 'mean bias', 'MedAE', 'MAE', 'RMSE',
                   'within 2 m', 'within 5 m', 'within 10 m', 'Spearman', 'r (log10)',
                   'model deeper'],
                  [[l, fmt(rep['runs'][l]['global']['n_cells']),
                    fmt(rep['runs'][l]['global']['bias_median'], 1),
                    fmt(rep['runs'][l]['global']['bias_mean'], 1),
                    fmt(rep['runs'][l]['global']['medae'], 1),
                    fmt(rep['runs'][l]['global']['mae'], 1),
                    fmt(rep['runs'][l]['global']['rmse'], 1),
                    fmt(rep['runs'][l]['global']['pct_within_2m'], 1) + ' %',
                    fmt(rep['runs'][l]['global']['pct_within_5m'], 1) + ' %',
                    fmt(rep['runs'][l]['global']['pct_within_10m'], 1) + ' %',
                    fmt(rep['runs'][l]['global'].get('spearman_r'), 3),
                    fmt(rep['runs'][l]['global'].get('pearson_r_log10'), 3),
                    fmt(rep['runs'][l]['global']['pct_model_deeper'], 1) + ' %']
                   for l in labels]), '']
    if fallback is not None:
        L += ['## Split by whether the aquifer thickness is real', '',
              'On the fallback cells the model may put the head below the aquifer bottom, '
              'so what it reports there is not a water table.', '',
              md_table(['run', 'group', 'cells', 'median bias', 'MedAE', 'within 5 m', 'Spearman'],
                       [[l, g, fmt(e['n_cells']), fmt(e['bias_median'], 1), fmt(e['medae'], 1),
                         fmt(e['pct_within_5m'], 1) + ' %', fmt(e.get('spearman_r'), 3)]
                        for l in labels
                        for g, e in (('thickness defined', rep['runs'][l].get('aquifer_thickness_defined')),
                                     ('%g m fallback' % AQDEPTH_DEFAULT,
                                      rep['runs'][l].get('aquifer_thickness_fallback')))
                        if e]), '']
    # Region and depth-class tables, built with plain loops: a nested
    # comprehension here cannot see the run label it needs.
    region_rows = []
    for e in rep['runs'][labels[0]]['by_region']:
        row = [e['region']]
        for l in labels:
            x = next((y for y in rep['runs'][l]['by_region'] if y['region'] == e['region']), None)
            row.append('-' if x is None else '%s / %s / %s / %s'
                       % (fmt(x['n_cells']), fmt(x['bias_median'], 1),
                          fmt(x['medae'], 1), fmt(x.get('spearman_r'), 3)))
        region_rows.append(row)
    depth_rows = []
    for e in rep['runs'][labels[0]]['by_observed_depth']:
        row = ['%s .. %s' % ('-inf' if e['obs_gt'] is None else fmt(e['obs_gt'], 0),
                             '+inf' if e['obs_le'] is None else fmt(e['obs_le'], 0))]
        for l in labels:
            x = next((y for y in rep['runs'][l]['by_observed_depth']
                      if y['obs_gt'] == e['obs_gt']), None)
            row.append('-' if x is None else '%s / %s / %s'
                       % (fmt(x['n_cells']), fmt(x['bias_median'], 1), fmt(x['medae'], 1)))
        depth_rows.append(row)
    L += ['## By region', '',
          'Boxes, non-overlapping. Each cell: number of grid cells / median bias [m] / '
          'median absolute error [m] / Spearman rank correlation.', '',
          md_table(['region'] + labels, region_rows), '',
          '## By observed depth class', '',
          'Each cell: number of grid cells / median bias [m] / median absolute error [m].', '',
          md_table(['observed depth (m)'] + labels, depth_rows), '']
    if figs:
        L += ['## Figures', ''] + ['- %s: `%s`' % (k, os.path.basename(v))
                                   for k, v in figs.items()] + ['']
    mp = os.path.join(args.outdir, '%s.md' % args.tag)
    with open(mp, 'w') as fh:
        fh.write('\n'.join(L))
    print('markdown ->', mp, flush=True)


if __name__ == '__main__':
    main()
