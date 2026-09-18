#!/usr/bin/env python
"""What did the coupling change? Coupled POC monthly output against the
offline production line over the same months.

Both runs are VIC-WUR, GWM=TRUE, the same parameter bundle, routing,
decomposition, forcing and initial state. The only difference is that the
coupled run hands its recharge and discharge to MODFLOW every month and gets
MODFLOW's river/drain baseflow back as a discharge forcing. Under GWM=TRUE
VIC's own OUT_BASEFLOW is zero by construction in both, so the returned water
shows up in OUT_DISCHARGE and nowhere else in VIC's water balance -- which is
exactly what makes the comparison clean.

One pass over the months: per-month area-weighted means for both runs, the
ten-year mean field of each and the difference, the returned-baseflow forcing
itself (so the discharge increase can be checked against what was injected),
and mean discharge at the major rivers. Writes JSON, markdown and figures.

Usage example:
    python compare_coupled_vs_offline.py \
        --offline-glob '/scratch-shared/sliu/prod/result_p1/prod_p1_monthly.*.nc' \
        --coupled-dir /path/Simulation_10yr/result/global/vic/nat_poc \
        --coupled-prefix nat_poc_5min_nogl \
        --forcing-dir /path/Simulation_10yr/tmp/global/vic_forcing \
        --domain /path/vic_global_5min_domain_nogl.nc \
        --year-start 1979 --year-end 1988 --outdir /path/accept --tag cpl_vs_off
"""

import argparse
import glob
import json
import os
from datetime import datetime, timezone

import numpy as np
import xarray as xr

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt                                   # noqa: E402
from matplotlib.colors import LogNorm, TwoSlopeNorm               # noqa: E402

FLUX_VARS = ['OUT_DISCHARGE', 'OUT_GWRECHARGE', 'OUT_RUNOFF', 'OUT_EVAP', 'OUT_BASEFLOW',
             'OUT_PREC', 'OUT_SWE', 'OUT_STREAM_MOIST', 'OUT_SOIL_MOIST']
RIVER_BOXES = {
    'Amazon': (-4.0, 2.0, -53.0, -48.0), 'Congo': (-8.0, 0.0, 10.0, 20.0),
    'Mississippi': (28.0, 33.0, -92.0, -88.0), 'Yangtze': (29.0, 33.0, 117.0, 123.0),
    'Ganges': (21.0, 26.0, 87.0, 92.0), 'Nile': (28.0, 33.0, 28.0, 34.0),
    'Yenisei': (65.0, 73.0, 78.0, 90.0), 'Lena': (66.0, 74.0, 120.0, 132.0),
    'Ob': (60.0, 69.0, 64.0, 76.0), 'Mekong': (8.0, 13.0, 103.0, 108.0),
    'Niger': (3.0, 9.0, 3.0, 9.0), 'Parana': (-36.0, -30.0, -61.0, -57.0),
    'Mackenzie': (65.0, 70.0, -137.0, -128.0), 'Danube': (43.0, 47.0, 27.0, 31.0),
}
Q_CLASSES = [(0, 1e-2), (1e-2, 1e-1), (1e-1, 1), (1, 10), (10, 100), (100, 1e3), (1e3, np.inf)]


def parse_args():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--offline-glob', required=True)
    p.add_argument('--coupled-dir', required=True)
    p.add_argument('--coupled-prefix', default='nat_poc_5min_nogl')
    p.add_argument('--forcing-dir', default=None,
                   help='vic_forcing dir holding glob_<mode>_<coupling>_forcing_discharge_<year>.nc')
    p.add_argument('--forcing-prefix', default='glob_nat_poc_forcing_discharge_')
    p.add_argument('--domain', required=True)
    p.add_argument('--year-start', type=int, required=True)
    p.add_argument('--year-end', type=int, required=True)
    p.add_argument('--outdir', required=True)
    p.add_argument('--tag', default='cpl_vs_off')
    p.add_argument('--no-figures', action='store_true')
    return p.parse_args()


def field2d(da):
    v = da.values.astype(np.float64)
    if v.ndim == 3:                       # nlayer: sum the column
        v = np.nansum(v, axis=0)
    return v


def main():
    args = parse_args()
    os.makedirs(args.outdir, exist_ok=True)
    dom = xr.open_dataset(args.domain)
    lat, lon = dom['lat'].values, dom['lon'].values
    land = np.nan_to_num(dom['mask'].values) == 1
    area = dom['area'].values.astype(np.float64)
    A = area[land].sum()

    off = xr.open_mfdataset(sorted(glob.glob(args.offline_glob)), combine='by_coords')
    months = [(y, m) for y in range(args.year_start, args.year_end + 1) for m in range(1, 13)]
    shape = land.shape
    acc = {v: {'off': np.zeros(shape), 'cpl': np.zeros(shape)} for v in FLUX_VARS}
    rows, n_used = [], 0
    for y, m in months:
        cf = os.path.join(args.coupled_dir, '%s.%04d-%02d.nc' % (args.coupled_prefix, y, m))
        if not os.path.exists(cf):
            print('  missing coupled month %04d-%02d, stopping' % (y, m), flush=True)
            break
        cpl = xr.open_dataset(cf)
        o_t = off.sel(time='%04d-%02d' % (y, m))
        if o_t.sizes['time'] != 1:
            raise SystemExit('offline month %04d-%02d has %d steps' % (y, m, o_t.sizes['time']))
        r = {'month': '%04d-%02d' % (y, m)}
        for v in FLUX_VARS:
            if v not in cpl or v not in off:
                continue
            fo = field2d(o_t[v].isel(time=0))
            fc = field2d(cpl[v].isel(time=0))
            acc[v]['off'] += np.where(land & np.isfinite(fo), fo, 0)
            acc[v]['cpl'] += np.where(land & np.isfinite(fc), fc, 0)
            ok = land & np.isfinite(fo) & np.isfinite(fc)
            r[v] = {'off': float(np.sum(fo[ok] * area[ok]) / A),
                    'cpl': float(np.sum(fc[ok] * area[ok]) / A)}
            r[v]['diff'] = r[v]['cpl'] - r[v]['off']
        if args.forcing_dir:
            ff = os.path.join(args.forcing_dir, '%s%04d.nc' % (args.forcing_prefix, y))
            if os.path.exists(ff):
                fd = xr.open_dataset(ff)
                sel = fd['discharge_mf'].sel(time='%04d-%02d' % (y, m))
                if sel.sizes['time'] >= 1:
                    fv = sel.isel(time=0).values.astype(np.float64)
                    okf = land & np.isfinite(fv)
                    r['returned_baseflow_forcing'] = {
                        'area_weighted_mean_m3s': float(np.sum(fv[okf] * area[okf]) / A),
                        'global_sum_m3s': float(np.sum(fv[okf])),
                        'n_positive_cells': int(np.sum(okf & (fv > 0)))}
                fd.close()
        cpl.close()
        rows.append(r)
        n_used += 1
        print('  %s' % r['month'], flush=True)
    if not n_used:
        raise SystemExit('no months compared')

    mean = {v: {'off': acc[v]['off'] / n_used, 'cpl': acc[v]['cpl'] / n_used} for v in FLUX_VARS}
    rep = {'script': os.path.basename(__file__), 'created_utc': datetime.now(timezone.utc).isoformat(),
           'offline_glob': args.offline_glob, 'coupled_dir': args.coupled_dir,
           'n_months': n_used, 'first': rows[0]['month'], 'last': rows[-1]['month'],
           'note': ('Both runs GWM=TRUE with identical VIC inputs; the coupled run additionally '
                    'receives MODFLOW river+drain baseflow as a monthly discharge forcing. '
                    'OUT_BASEFLOW is zero in both by construction.'),
           'ten_year_mean': {}, 'discharge_change_by_class': [], 'rivers': [], 'monthly': rows}
    for v in FLUX_VARS:
        o, c = mean[v]['off'], mean[v]['cpl']
        ok = land & np.isfinite(o) & np.isfinite(c)
        d = c - o
        e = {'off_area_weighted': float(np.sum(o[ok] * area[ok]) / A),
             'cpl_area_weighted': float(np.sum(c[ok] * area[ok]) / A)}
        e['diff'] = e['cpl_area_weighted'] - e['off_area_weighted']
        e['ratio'] = e['cpl_area_weighted'] / e['off_area_weighted'] if e['off_area_weighted'] else None
        e['diff_p05'] = float(np.percentile(d[ok], 5)); e['diff_p50'] = float(np.percentile(d[ok], 50))
        e['diff_p95'] = float(np.percentile(d[ok], 95))
        e['n_cells_increase'] = int(np.sum(ok & (d > 0))); e['n_cells_decrease'] = int(np.sum(ok & (d < 0)))
        rep['ten_year_mean'][v] = e

    # discharge change, stratified by the offline discharge magnitude
    o, c = mean['OUT_DISCHARGE']['off'], mean['OUT_DISCHARGE']['cpl']
    ok = land & np.isfinite(o) & np.isfinite(c) & (o > 0)
    ratio = np.where(ok, c / np.where(ok, o, 1), np.nan)
    for lo, hi in Q_CLASSES:
        s = ok & (o > lo) & (o <= hi)
        if s.sum() < 10:
            continue
        rep['discharge_change_by_class'].append({
            'off_q_gt': lo, 'off_q_le': None if np.isinf(hi) else hi, 'n_cells': int(s.sum()),
            'ratio_p05': float(np.percentile(ratio[s], 5)), 'ratio_p50': float(np.percentile(ratio[s], 50)),
            'ratio_p95': float(np.percentile(ratio[s], 95)),
            'sum_off_m3s': float(o[s].sum()), 'sum_cpl_m3s': float(c[s].sum())})
    for name, (la0, la1, lo0, lo1) in RIVER_BOXES.items():
        i = np.where((lat >= la0) & (lat <= la1))[0]; j = np.where((lon >= lo0) & (lon <= lo1))[0]
        so, sc = o[np.ix_(i, j)], c[np.ix_(i, j)]
        if np.all(np.isnan(so)):
            continue
        k = np.unravel_index(np.nanargmax(so), so.shape)
        rep['rivers'].append({'river': name, 'lat': float(lat[i[k[0]]]), 'lon': float(lon[j[k[1]]]),
                              'off_m3s': float(so[k]), 'cpl_m3s': float(sc[k]),
                              'ratio': float(sc[k] / so[k]) if so[k] else None})
    jp = os.path.join(args.outdir, '%s.json' % args.tag)
    figs = {}
    if not args.no_figures:
        import cartopy.crs as ccrs
        pre = os.path.join(args.outdir, args.tag)
        x = np.arange(n_used); lab = [r['month'] for r in rows]; tick = np.arange(0, n_used, 12)
        fig, axes = plt.subplots(4, 1, figsize=(13, 13), sharex=True)
        for ax, v, unit in zip(axes, ['OUT_DISCHARGE', 'OUT_GWRECHARGE', 'OUT_EVAP', 'OUT_RUNOFF'],
                               ['m3/s (mean)', 'mm/month', 'mm/month', 'mm/month']):
            ax.plot(x, [r[v]['off'] for r in rows], color='0.4', lw=1.4, label='offline')
            ax.plot(x, [r[v]['cpl'] for r in rows], color='tab:blue', lw=1.6, label='coupled')
            ax.set_ylabel('%s\n[%s]' % (v.replace('OUT_', ''), unit)); ax.grid(alpha=0.3); ax.legend(fontsize=8)
        if 'returned_baseflow_forcing' in rows[0]:
            ax2 = axes[0].twinx()
            ax2.plot(x, [r.get('returned_baseflow_forcing', {}).get('global_sum_m3s', np.nan) / 1e3 for r in rows],
                     color='tab:red', lw=1, ls='--', label='returned MODFLOW baseflow, global sum')
            ax2.set_ylabel('returned baseflow\n[10^3 m3/s, global sum]', color='tab:red')
            ax2.legend(fontsize=8, loc='lower right')
        axes[0].set_title('Coupled POC vs offline production, area-weighted means, %d months' % n_used)
        axes[-1].set_xticks(tick); axes[-1].set_xticklabels([lab[i] for i in tick], rotation=45)
        fig.tight_layout(); figs['series'] = pre + '_series.png'
        fig.savefig(figs['series'], dpi=130, bbox_inches='tight'); plt.close(fig)

        fig = plt.figure(figsize=(13, 6.2)); ax = plt.axes(projection=ccrs.PlateCarree())
        lr = np.where(ok & (c > 0), np.log10(np.where(ok & (c > 0), c, 1) / np.where(ok, o, 1)), np.nan)
        lim = float(np.nanpercentile(np.abs(lr[np.isfinite(lr)]), 98)) or 1
        m = ax.pcolormesh(lon, lat, lr, cmap='RdBu_r', norm=TwoSlopeNorm(vmin=-lim, vcenter=0, vmax=lim),
                          transform=ccrs.PlateCarree(), shading='auto')
        ax.coastlines(resolution='110m', linewidth=0.4, color='0.3'); ax.set_global()
        ax.set_title('log10(coupled / offline) ten-year mean discharge — red = more flow with coupling', fontsize=11)
        fig.colorbar(m, ax=ax, shrink=0.75, pad=0.02, extend='both').set_label('log10 ratio')
        fig.tight_layout(); figs['discharge_ratio'] = pre + '_discharge_ratio.png'
        fig.savefig(figs['discharge_ratio'], dpi=130, bbox_inches='tight'); plt.close(fig)

        fig = plt.figure(figsize=(13, 6.2)); ax = plt.axes(projection=ccrs.PlateCarree())
        dr = mean['OUT_GWRECHARGE']['cpl'] - mean['OUT_GWRECHARGE']['off']
        dr = np.where(land, dr, np.nan)
        lim = float(np.nanpercentile(np.abs(dr[np.isfinite(dr)]), 99)) or 1
        m = ax.pcolormesh(lon, lat, dr, cmap='RdBu_r', norm=TwoSlopeNorm(vmin=-lim, vcenter=0, vmax=lim),
                          transform=ccrs.PlateCarree(), shading='auto')
        ax.coastlines(resolution='110m', linewidth=0.4, color='0.3'); ax.set_global()
        ax.set_title('Coupled minus offline: ten-year mean monthly recharge [mm/month]', fontsize=11)
        fig.colorbar(m, ax=ax, shrink=0.75, pad=0.02, extend='both').set_label('mm/month')
        fig.tight_layout(); figs['recharge_diff'] = pre + '_recharge_diff.png'
        fig.savefig(figs['recharge_diff'], dpi=130, bbox_inches='tight'); plt.close(fig)
        for k, v in figs.items():
            print('figure ->', v, flush=True)
    rep['figures'] = figs
    with open(jp, 'w') as f:
        json.dump(rep, f, indent=2)

    def f2(v, n=2):
        return '-' if v is None else ('{:,.{}f}'.format(v, n) if isinstance(v, float) else '{:,}'.format(v))
    L = ['# 耦合到底改变了什么 — %s' % args.tag, '',
         '生成 %s。%d 个月（%s … %s）。%s' % (rep['created_utc'], n_used, rep['first'], rep['last'], rep['note']), '',
         '## 1. 十年平均（domain 面积加权）', '',
         '| 变量 | 离线 | 耦合 | 差 | 比 | 差值 p5 / p50 / p95 | 增加格 / 减少格 |', '| --- | --- | --- | --- | --- | --- | --- |']
    for v in FLUX_VARS:
        e = rep['ten_year_mean'].get(v)
        if not e:
            continue
        L.append('| %s | %s | %s | %s | %s | %s / %s / %s | %s / %s |' % (
            v, f2(e['off_area_weighted'], 3), f2(e['cpl_area_weighted'], 3), f2(e['diff'], 3), f2(e['ratio'], 3),
            f2(e['diff_p05'], 2), f2(e['diff_p50'], 2), f2(e['diff_p95'], 2), f2(e['n_cells_increase']), f2(e['n_cells_decrease'])))
    L += ['', '## 2. 流量变化按离线流量分级', '',
          '| 离线 Qmean 区间 (m3/s) | 格数 | 比值 p5 | p50 | p95 | Σ离线 | Σ耦合 |', '| --- | --- | --- | --- | --- | --- | --- |']
    for e in rep['discharge_change_by_class']:
        L.append('| %s .. %s | %s | %s | %s | %s | %s | %s |' % (
            f2(e['off_q_gt'], 2), 'inf' if e['off_q_le'] is None else f2(e['off_q_le'], 0), f2(e['n_cells']),
            f2(e['ratio_p05'], 3), f2(e['ratio_p50'], 3), f2(e['ratio_p95'], 3), f2(e['sum_off_m3s'], 0), f2(e['sum_cpl_m3s'], 0)))
    L += ['', '## 3. 大河（下游窗口内离线最大格，两者同一格）', '',
          '| 河 | 离线 m3/s | 耦合 m3/s | 比 | lat, lon |', '| --- | --- | --- | --- | --- |']
    for e in rep['rivers']:
        L.append('| %s | %s | %s | %s | %s, %s |' % (e['river'], f2(e['off_m3s'], 1), f2(e['cpl_m3s'], 1),
                                                     f2(e['ratio'], 3), f2(e['lat'], 3), f2(e['lon'], 3)))
    if 'returned_baseflow_forcing' in rows[-1]:
        # The injected forcing is a LOCAL rate per cell while OUT_DISCHARGE is
        # ROUTED and accumulates downstream, so their area-weighted means are
        # not comparable (a unit injected at a headwater appears in the
        # discharge of every cell below it). The closure that means something
        # is volumetric: what MODFLOW returned to the rivers over the whole
        # domain against what VIC gave it as recharge.
        S_PER_YR = 365.25 * 86400.0
        inj = np.array([r['returned_baseflow_forcing']['global_sum_m3s'] for r in rows
                        if 'returned_baseflow_forcing' in r])
        rch_km3 = rep['ten_year_mean']['OUT_GWRECHARGE']['cpl_area_weighted'] * 12 / 1000.0 * A / 1e9
        inj_km3 = float(inj.mean()) * S_PER_YR / 1e9
        rep['closure'] = {'returned_baseflow_global_km3_yr': inj_km3, 'recharge_global_km3_yr': rch_km3,
                          'returned_over_recharge': inj_km3 / rch_km3 if rch_km3 else None,
                          'returned_first_month_m3s': float(inj[0]), 'returned_last_month_m3s': float(inj[-1]),
                          'note': ('returned/recharge < 1 is aquifer storage gain plus coastal CHD outflow; '
                                   'the first year is the feedback spin-up (month one injects nothing)')}
        L += ['', '## 4. 回灌闭合（体积，全域）', '',
              '注入 forcing 是逐格本地速率，OUT_DISCHARGE 沿河累积，两者面积平均不可比；用全域体积闭合。', '',
              '| | km3/yr |', '| --- | --- |',
              '| MODFLOW 还给河道的 baseflow（十年均） | %s |' % f2(inj_km3, 0),
              '| VIC 给含水层的补给（十年均） | %s |' % f2(rch_km3, 0),
              '| 回灌 / 补给 | %s |' % f2(rep['closure']['returned_over_recharge'], 3)]
    if figs:
        L += ['', '## 5. 图', ''] + ['- `%s`' % os.path.basename(v) for v in figs.values()]
    mp = os.path.join(args.outdir, '%s.md' % args.tag)
    with open(mp, 'w') as f:
        f.write('\n'.join(L) + '\n')
    print('markdown ->', mp, flush=True)
    with open(jp, 'w') as f:
        json.dump(rep, f, indent=2)
    print('JSON ->', jp, flush=True)


if __name__ == '__main__':
    main()
