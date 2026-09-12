#!/usr/bin/env python
"""Acceptance pass over a VIC-WUR / MODFLOW coupled POC run.

One pass over the monthly VIC output and the monthly MODFLOW head, plus the
job logs, answering four questions:

  1. Is it complete and continuous? Every month present once, in order, with a
     head and a state beside it.
  2. Did anything fail quietly? Water and energy balance residuals, MODFLOW
     normal terminations, ERROR lines.
  3. Is it actually coupled? The head has to move month to month and drift away
     from the steady state that seeded it; if the head is static the feedback
     is not reaching MODFLOW, and if discharge never changes the baseflow is
     not reaching VIC.
  4. Is it drifting somewhere sensible? Water table depth against the steady
     state, and the seasonal cycle of recharge and discharge.

Writes <tag>_accept.json, <tag>_accept.md and time-series figures. Reads each
file once and keeps only scalars, so memory stays flat over a long run.

Usage example:
    python accept_coupled_poc.py \
        --sim-root /path/coupled/Simulation_10yr \
        --mode nat --coupling poc --suffix 5min_nogl \
        --domain /path/vic_global_5min_domain_nogl.nc \
        --dem /path/07mf_input/dem_ini_oc.nc \
        --initial-head /path/static/global/initial_head_gv2p41_5min_nogl.nc \
        --log-dir /path/coupled/Simulation/log/global \
        --outdir /path/accept --tag cplpoc
"""

import argparse
import glob
import json
import os
import re
import sys
from datetime import datetime, timezone

import numpy as np
import xarray as xr

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt                                   # noqa: E402

VIC_SCALARS = ['OUT_WATER_ERROR', 'OUT_ENERGY_ERROR', 'OUT_GWRECHARGE',
               'OUT_DISCHARGE', 'OUT_BASEFLOW', 'OUT_EVAP', 'OUT_RUNOFF',
               'OUT_PREC', 'OUT_SWE']


def parse_args():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--sim-root', required=True)
    p.add_argument('--mode', default='nat')
    p.add_argument('--coupling', default='poc')
    p.add_argument('--suffix', default='5min_nogl')
    p.add_argument('--domain', required=True)
    p.add_argument('--dem', required=True)
    p.add_argument('--dem-var', default='elev')
    p.add_argument('--aqdepth', default=None,
                   help='Raw aquifer thickness, to split the artesian growth by whether '
                        'the cell falls back to the uniform default')
    p.add_argument('--initial-head', default=None,
                   help='The steady-state head the run was seeded with')
    p.add_argument('--log-dir', default=None)
    p.add_argument('--mf-listing', default=None,
                   help='MODFLOW .lst in the workspace. The coupled driver never '
                        'prints a budget -- that print belongs to mf6_steady_state -- '
                        'so the discrepancy has to come from the listing, which the '
                        'driver overwrites every month, hence only the latest.')
    p.add_argument('--outdir', required=True)
    p.add_argument('--tag', default='cplpoc')
    p.add_argument('--no-figures', action='store_true')
    return p.parse_args()


def q(v, sel):
    x = v[sel]
    x = x[np.isfinite(x)]
    if x.size == 0:
        return None
    return {'mean': float(x.mean()), 'p05': float(np.percentile(x, 5)),
            'p50': float(np.percentile(x, 50)), 'p95': float(np.percentile(x, 95)),
            'min': float(x.min()), 'max': float(x.max())}


def main():
    args = parse_args()
    os.makedirs(args.outdir, exist_ok=True)
    name = '%s_%s' % (args.mode, args.coupling)

    dom = xr.open_dataset(args.domain)
    land = np.nan_to_num(dom['mask'].values) == 1
    area = dom['area'].values.astype(np.float64)
    area_land = area[land].sum()
    dem = xr.open_dataset(args.dem)[args.dem_var].values.astype(np.float64)

    h0 = None
    if args.initial_head:
        h0 = xr.open_dataarray(args.initial_head).values[0].astype(np.float64)

    vic_dir = os.path.join(args.sim_root, 'result', 'global', 'vic', name)
    gwl_dir = os.path.join(args.sim_root, 'result', 'global', 'modflow', 'gwl', name)
    state_dir = os.path.join(args.sim_root, 'state', 'global', 'vic')

    vic_files = sorted(glob.glob(os.path.join(vic_dir, '%s_%s.*.nc' % (name, args.suffix))))
    if not vic_files:
        sys.exit('ERROR: no VIC monthly output under %s' % vic_dir)

    months, rows = [], []
    prev_head = None
    for f in vic_files:
        ym = re.search(r'\.(\d{4})-(\d{2})\.nc$', f)
        if not ym:
            continue
        y, m = int(ym.group(1)), int(ym.group(2))
        months.append('%04d-%02d' % (y, m))
        r = {'month': '%04d-%02d' % (y, m), 'vic_file': os.path.basename(f)}

        ds = xr.open_dataset(f)
        for v in VIC_SCALARS:
            if v not in ds:
                r[v] = None
                continue
            a = ds[v].squeeze(drop=True).values.astype(np.float64)
            if a.ndim > 2:                      # soil layers etc.
                a = a[0]
            r[v] = q(a, land)
            if v == 'OUT_GWRECHARGE':
                ok = land & np.isfinite(a)
                r['recharge_area_weighted_mm_month'] = float(
                    np.sum(a[ok] * area[ok]) / area_land)
            if v == 'OUT_WATER_ERROR':
                r['n_water_error_gt_1mm'] = int(np.sum(land & (np.abs(a) > 1.0)))
                r['n_water_error_gt_100mm'] = int(np.sum(land & (np.abs(a) > 100.0)))
        ds.close()

        # MODFLOW head for the last day of the month
        cand = sorted(glob.glob(os.path.join(gwl_dir, 'mf_%s_gwl_%04d%02d*.nc' % (name, y, m))))
        if cand:
            g = xr.open_dataarray(cand[0])
            head = g.values[0].astype(np.float64)
            g.close()
            r['gwl_file'] = os.path.basename(cand[0])
            r['head_top'] = q(head, land)
            wtd = dem - head
            r['wtd'] = q(wtd, land)
            r['n_head_above_surface'] = int(np.sum(land & (wtd < 0)))
            if prev_head is not None:
                d = head - prev_head
                r['head_change_vs_prev_month'] = q(d, land)
                r['n_head_moved_gt_0p01m'] = int(np.sum(land & (np.abs(d) > 0.01)))
            if h0 is not None:
                d0 = head - h0
                r['head_change_vs_steady_state'] = q(d0, land)
            prev_head = head
        else:
            r['gwl_file'] = None
        rows.append(r)
        print('  %s done' % r['month'], flush=True)

    # ---- logs -------------------------------------------------------------
    logs = {}
    if args.log_dir:
        outs = sorted(glob.glob(os.path.join(args.log_dir, 'cpl_poc_*.out')))
        budgets, terms, errs, elapsed = [], 0, 0, []
        for lf in outs:
            txt = open(lf, errors='replace').read()
            terms += txt.count('Normal termination')
            for mm in re.finditer(r'Time elapsed for (\S+): (\d+) hours (\d+) minutes', txt):
                elapsed.append(int(mm.group(2)) * 60 + int(mm.group(3)))
            ef = lf[:-4] + '.err'
            if os.path.exists(ef):
                errs += sum(1 for ln in open(ef, errors='replace') if '[ERROR]' in ln)
        logs = {'n_logs': len(outs), 'n_normal_termination': terms,
                'n_error_lines': errs,
                'minutes_per_month_median': (float(np.median(elapsed)) if elapsed else None),
                'minutes_per_month_max': (float(max(elapsed)) if elapsed else None)}
    if args.mf_listing and os.path.exists(args.mf_listing):
        disc = re.findall(r'PERCENT DISCREPANCY\s*=\s*([-\d.]+)',
                          open(args.mf_listing, errors='replace').read())
        logs['listing'] = os.path.basename(args.mf_listing)
        logs['budget_discrepancy_pct_latest_month'] = (
            [float(d) for d in disc] if disc else None)

    n_states = len(glob.glob(os.path.join(state_dir, '*.nc')))
    # continuity of the month sequence
    idx = [int(mm[:4]) * 12 + int(mm[5:]) - 1 for mm in months]
    gaps = [months[i] for i in range(1, len(idx)) if idx[i] - idx[i - 1] != 1]

    rep = {
        'script': os.path.basename(__file__),
        'created_utc': datetime.now(timezone.utc).isoformat(),
        'sim_root': args.sim_root, 'run': name,
        'completeness': {
            'n_vic_months': len(months),
            'first_month': months[0] if months else None,
            'last_month': months[-1] if months else None,
            'n_gwl_files': sum(1 for r in rows if r.get('gwl_file')),
            'n_state_files': n_states,
            'months_with_a_gap_before_them': gaps,
            'sequence_continuous': len(gaps) == 0,
            'duplicate_months': sorted({m for m in months if months.count(m) > 1}),
        },
        'logs': logs,
        'monthly': rows,
    }

    # coupling evidence, summarised
    # Where the artesian cells are growing decides whether it is physics or the
    # known-degenerate aquifer-thickness fallback.
    if h0 is not None and len(rows) > 1:
        first = next((r for r in rows if r.get('gwl_file')), None)
        last = next((r for r in reversed(rows) if r.get('gwl_file')), None)
        if first and last:
            fa = xr.open_dataarray(os.path.join(gwl_dir, first['gwl_file'])).values[0].astype(np.float64)
            la = xr.open_dataarray(os.path.join(gwl_dir, last['gwl_file'])).values[0].astype(np.float64)
            aq_raw = xr.open_dataarray(args.aqdepth).values.astype(np.float64) if args.aqdepth else None
            fb = (land & (np.isnan(aq_raw) | (aq_raw < 0))) if aq_raw is not None else None
            a1 = land & ((dem - fa) < 0)
            a2 = land & ((dem - la) < 0)
            new_art = a2 & ~a1
            n = int(new_art.sum())
            rep_art = {'first_month': first['month'], 'last_month': last['month'],
                       'n_artesian_first': int(a1.sum()), 'n_artesian_last': int(a2.sum()),
                       'n_newly_artesian': n,
                       'n_no_longer_artesian': int((a1 & ~a2).sum())}
            if n:
                rep_art['newly_artesian_median_elevation_m'] = float(np.nanmedian(dem[new_art]))
                rep_art['domain_median_elevation_m'] = float(np.nanmedian(dem[land]))
                rep_art['newly_artesian_median_head_rise_m'] = float(np.nanmedian((la - h0)[new_art]))
                if fb is not None:
                    rep_art['pct_newly_artesian_on_aqdepth_fallback'] = float(
                        100.0 * np.sum(new_art & fb) / n)
                    rep_art['pct_domain_on_aqdepth_fallback'] = float(
                        100.0 * fb.sum() / land.sum())
            d0 = la - h0
            rep_art['head_vs_steady_state_last_month'] = {
                'p50': float(np.nanmedian(d0[land])),
                'p05': float(np.nanpercentile(d0[land], 5)),
                'p95': float(np.nanpercentile(d0[land], 95)),
                'n_up_gt_1m': int(np.sum(land & (d0 > 1))),
                'n_down_gt_1m': int(np.sum(land & (d0 < -1)))}
            rep['artesian_growth'] = rep_art

    moved = [r.get('n_head_moved_gt_0p01m') for r in rows if r.get('n_head_moved_gt_0p01m') is not None]
    dss = [r['head_change_vs_steady_state']['mean'] for r in rows
           if r.get('head_change_vs_steady_state')]
    rep['coupling_evidence'] = {
        'months_with_head_comparison': len(moved),
        'min_cells_head_moved_between_months': int(min(moved)) if moved else None,
        'median_cells_head_moved_between_months': float(np.median(moved)) if moved else None,
        'head_static_in_any_month': bool(moved and min(moved) == 0),
        'mean_head_change_vs_steady_state_first': dss[0] if dss else None,
        'mean_head_change_vs_steady_state_last': dss[-1] if dss else None,
    }

    jp = os.path.join(args.outdir, '%s_accept.json' % args.tag)
    with open(jp, 'w') as f:
        json.dump(rep, f, indent=2)
    print('JSON ->', jp, flush=True)

    # ---- figures ----------------------------------------------------------
    figs = {}
    if not args.no_figures and rows:
        x = np.arange(len(rows))
        lab = [r['month'] for r in rows]
        tick = np.arange(0, len(rows), max(1, len(rows) // 12))
        fig, axes = plt.subplots(4, 1, figsize=(13, 13), sharex=True)
        axes[0].plot(x, [r.get('recharge_area_weighted_mm_month') for r in rows], lw=1.5)
        axes[0].set_ylabel('recharge\n[mm/month]'); axes[0].grid(alpha=0.3)
        axes[0].set_title('Coupled %s — monthly series over %d months' % (name, len(rows)))
        axes[1].plot(x, [r['OUT_DISCHARGE']['mean'] if r.get('OUT_DISCHARGE') else np.nan
                         for r in rows], lw=1.5, color='tab:blue')
        axes[1].set_ylabel('mean discharge\n[m3/s]'); axes[1].grid(alpha=0.3)
        axes[2].plot(x, [r['wtd']['p50'] if r.get('wtd') else np.nan for r in rows],
                     lw=1.5, color='tab:green', label='median')
        axes[2].plot(x, [r['wtd']['mean'] if r.get('wtd') else np.nan for r in rows],
                     lw=1.2, color='tab:olive', label='mean')
        axes[2].set_ylabel('water table depth\n[m]'); axes[2].grid(alpha=0.3); axes[2].legend(fontsize=8)
        axes[3].plot(x, [r['head_change_vs_steady_state']['mean']
                         if r.get('head_change_vs_steady_state') else np.nan for r in rows],
                     lw=1.5, color='tab:red')
        axes[3].axhline(0, color='0.5', lw=0.8)
        axes[3].set_ylabel('mean head minus\nsteady state [m]'); axes[3].grid(alpha=0.3)
        axes[3].set_xticks(tick); axes[3].set_xticklabels([lab[i] for i in tick], rotation=45)
        fig.tight_layout()
        figs['series'] = os.path.join(args.outdir, '%s_series.png' % args.tag)
        fig.savefig(figs['series'], dpi=130, bbox_inches='tight')
        plt.close(fig)
        print('figure ->', figs['series'], flush=True)
    rep['figures'] = figs
    with open(jp, 'w') as f:
        json.dump(rep, f, indent=2)

    # ---- markdown ---------------------------------------------------------
    c = rep['completeness']
    ce = rep['coupling_evidence']

    def f2(x, n=3):
        return '-' if x is None else ('{:,.{}f}'.format(x, n) if isinstance(x, float)
                                      else '{:,}'.format(x))
    L = ['# 耦合 POC 验收 — %s' % args.tag, '',
         '生成 %s，脚本 `%s`。运行目录 `%s`。' % (rep['created_utc'], rep['script'], args.sim_root), '',
         '## 1. 完整性', '',
         '| 项 | 值 |', '| --- | --- |',
         '| VIC 月输出 | %s（%s … %s） |' % (f2(c['n_vic_months']), c['first_month'], c['last_month']),
         '| MODFLOW 水头文件 | %s |' % f2(c['n_gwl_files']),
         '| 状态文件 | %s |' % f2(c['n_state_files']),
         '| 月序列连续 | %s |' % ('是' if c['sequence_continuous'] else '否：%s' % c['months_with_a_gap_before_them']),
         '| 重复月 | %s |' % (c['duplicate_months'] or '无'), '',
         '## 2. 有没有静默失败', '',
         '| 项 | 值 |', '| --- | --- |',
         '| MODFLOW `Normal termination` | %s |' % f2(logs.get('n_normal_termination')),
         '| `[ERROR]` 行 | %s |' % f2(logs.get('n_error_lines')),
         '| MODFLOW listing 水量残差（最近一月） | %s %% |'
         % (', '.join('%g' % x for x in logs['budget_discrepancy_pct_latest_month'])
            if logs.get('budget_discrepancy_pct_latest_month') else '-'),
         '| 单月耗时 中位 / 最大 | %s / %s 分钟 |' % (f2(logs.get('minutes_per_month_median'), 0),
                                                 f2(logs.get('minutes_per_month_max'), 0)), '',
         '## 3. 耦合是否真的在动', '',
         '| 项 | 值 |', '| --- | --- |',
         '| 月间水头变化 > 0.01 m 的格数（最小 / 中位） | %s / %s |'
         % (f2(ce['min_cells_head_moved_between_months']), f2(ce['median_cells_head_moved_between_months'], 0)),
         '| 是否有某月水头完全不动 | %s |' % ('**是，异常**' if ce['head_static_in_any_month'] else '否'),
         '| 相对稳态的平均水头变化（首月 → 末月） | %s → %s m |'
         % (f2(ce['mean_head_change_vs_steady_state_first'], 2),
            f2(ce['mean_head_change_vs_steady_state_last'], 2)), '',
         ]
    ag = rep.get('artesian_growth')
    if ag:
        L += ['## 4. 承压格点的增长：是物理还是退化格', '',
              '| 项 | 值 |', '| --- | --- |',
              '| 承压格 %s → %s | %s → %s |' % (ag['first_month'], ag['last_month'],
                                              f2(ag['n_artesian_first']), f2(ag['n_artesian_last'])),
              '| 新增 / 消失 | %s / %s |' % (f2(ag['n_newly_artesian']), f2(ag['n_no_longer_artesian'])),
              '| 新增格中位海拔 vs 全域 | %s m vs %s m |'
              % (f2(ag.get('newly_artesian_median_elevation_m'), 0),
                 f2(ag.get('domain_median_elevation_m'), 0)),
              '| 新增格里含水层厚度回退格占比 vs 全域 | %s %% vs %s %% |'
              % (f2(ag.get('pct_newly_artesian_on_aqdepth_fallback'), 1),
                 f2(ag.get('pct_domain_on_aqdepth_fallback'), 1)),
              '| 新增格相对稳态的水头抬升（中位） | %s m |'
              % f2(ag.get('newly_artesian_median_head_rise_m'), 2), '']
        hv = ag['head_vs_steady_state_last_month']
        L += ['末月相对稳态水头：中位 %s m，p5 %s，p95 %s；升高 > 1 m 的 %s 格，降低 > 1 m 的 %s 格。'
              % (f2(hv['p50'], 3), f2(hv['p05'], 2), f2(hv['p95'], 2),
                 f2(hv['n_up_gt_1m']), f2(hv['n_down_gt_1m'])), '']
    L += ['## 5. 逐月摘要（每 6 个月抽样）', '',
         '| 月 | recharge mm/mo | 平均 discharge m3/s | WTD 中位 m | 承压格 | 水量误差 >1mm 格数 |',
         '| --- | --- | --- | --- | --- | --- |']
    for r in rows[::6]:
        L.append('| %s | %s | %s | %s | %s | %s |' % (
            r['month'], f2(r.get('recharge_area_weighted_mm_month'), 2),
            f2(r['OUT_DISCHARGE']['mean'] if r.get('OUT_DISCHARGE') else None, 3),
            f2(r['wtd']['p50'] if r.get('wtd') else None, 2),
            f2(r.get('n_head_above_surface')), f2(r.get('n_water_error_gt_1mm'))))
    L += ['']
    if figs:
        L += ['## 6. 图', ''] + ['- `%s`' % os.path.basename(v) for v in figs.values()] + ['']
    mp = os.path.join(args.outdir, '%s_accept.md' % args.tag)
    with open(mp, 'w') as f:
        f.write('\n'.join(L))
    print('markdown ->', mp, flush=True)


if __name__ == '__main__':
    main()
