#!/usr/bin/env python
"""QA for the three MODFLOW 6 steady-state hydrological inputs.

Compares a NEW set of VIC-WUR products (recharge, mean discharge, bankfull
discharge) against the REFERENCE set the steady-state workflow used before,
on the active VIC domain, and writes:

  <outdir>/<tag>_qa.json    machine-readable diagnostics
  <outdir>/<tag>_qa.md      the same, as a table-shaped report
  <outdir>/<tag>_recharge.png, _discharge.png, _bankfull.png,
  <outdir>/<tag>_recharge_diff.png

What it checks
--------------
1. Per field: NaN / negative / zero cells inside the active domain, and NaN
   cells outside it (which must equal the number of inactive cells -- a
   product that is valid over the ocean is a product on the wrong grid).
2. Recharge: area-weighted global mean (the historical value is ~227 mm/yr),
   p5/p50/p95, and the difference against the reference product.
3. Discharge: the outlet cell of the world's major rivers, new vs reference.
   The outlet is taken as the cell of maximum mean discharge inside a box
   around the river mouth, found independently in each product, so a shifted
   outlet shows up as a shifted cell rather than as a wrong number.
4. Bankfull: Qbank/Qmean percentiles, the fraction with Qbank < Qmean and the
   number of zero-bankfull cells -- but STRATIFIED by mean discharge class.
   The audit (section 2.4) records a median ratio of 26.6 with a known
   headwater bias, so the ratio has to be read per magnitude class rather
   than accepted as one global number.
5. Cross-check: the daily-derived mean discharge shipped inside the bankfull
   product against the monthly-derived DISCHARGE_INPUT. They come from
   different files and different aggregations and should still agree.

Usage example:
    python qa_mf_ss_inputs.py \
        --new-mean     .../mean41yr_1979_2019_natpcv_gwm_v1.nc \
        --new-bankfull .../bankfull_discharge_daily_1979_2019_natpcv_gwm_v1.nc \
        --ref-mean     .../mean30year_1979_2010_vicwur5min.nc \
        --ref-bankfull .../bankfull_discharge_daily_1979_2018.nc \
        --domain       .../vic_global_5min_domain_nogl.nc \
        --outdir       .../qa --tag prod41_gwm_v1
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

# Historical reference values, docs/MODFLOW_SteadyState_历史审计与重构方案_20260822.md
AUDIT = {
    'recharge_global_mean_mm_yr': 227.0,   # section 2.2
    'ratio_qbank_qmean_median': 26.6,      # section 2.4
    'ratio_qbank_qmean_p05': 9.2,
    'ratio_qbank_qmean_p95': 68.5,
    'pct_qbank_below_qmean': 0.10,
    'n_zero_bankfull_cells': 37819,
}

# Search boxes over the LOWER COURSE of each river: (lat0, lat1, lon0, lon1).
# Deliberately generous. This is not a gauged station comparison: VIC-WUR routes
# some basins well short of their real mouth (with the placeholder product a
# tight box at the Congo mouth returns 750 m3/s against a real ~41,000, and the
# basin maximum sits inland at 3.0 S, 17.2 E), so a box that only covers the
# coast would compare two products at a cell that carries no river. What the
# table is for is a like-for-like comparison of the same large-river cell in
# both products; the located lat/lon is printed so a shifted outlet is visible.
RIVER_BOXES = {
    'Amazon':      (-4.0, 2.0, -53.0, -48.0),
    'Congo':       (-8.0, 0.0, 10.0, 20.0),
    'Mississippi': (28.0, 33.0, -92.0, -88.0),
    'Yangtze':     (29.0, 33.0, 117.0, 123.0),
    'Ganges':      (21.0, 26.0, 87.0, 92.0),
    'Nile':        (28.0, 33.0, 28.0, 34.0),
    'Yenisei':     (65.0, 73.0, 78.0, 90.0),
    'Lena':        (66.0, 74.0, 120.0, 132.0),
    'Ob':          (60.0, 69.0, 64.0, 76.0),
    'Mekong':      (8.0, 13.0, 103.0, 108.0),
    'Niger':       (3.0, 9.0, 3.0, 9.0),
    'Parana':      (-36.0, -30.0, -61.0, -57.0),
    'Mackenzie':   (65.0, 70.0, -137.0, -128.0),
    'Amur':        (48.0, 56.0, 128.0, 145.0),
    'Volga':       (44.0, 49.0, 45.0, 51.0),
    'Danube':      (43.0, 47.0, 27.0, 31.0),
}

# Windows over large inland water bodies. The natural-line parameter bundle has
# no open-water class, so lakes are parameterised as bare soil and produce a
# land-like recharge over open water (the Great Lakes forensics of 2026-09-06
# measured ~520 mm/yr over 3,188 pure bare-soil cells there). These cells are
# active in the domain and this QA only quantifies them; deciding what the RCH
# package should do with them is a science call, not a preprocessing one.
LAKE_BOXES = {
    'Great Lakes':   (41.0, 49.5, -93.0, -76.0),
    'Caspian Sea':   (36.5, 47.5, 46.5, 55.0),
    'Lake Victoria': (-3.0, 0.5, 31.5, 35.0),
    'Lake Baikal':   (51.0, 56.0, 103.0, 110.0),
}

# Mean-discharge classes for the stratified bankfull diagnostic (m3/s)
QMEAN_EDGES = [0.0, 1e-3, 1e-2, 1e-1, 1.0, 10.0, 100.0, 1000.0, np.inf]


def parse_args():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--new-mean', required=True, help='New recharge/discharge product')
    p.add_argument('--new-bankfull', required=True, help='New bankfull product')
    p.add_argument('--ref-mean', required=True, help='Reference recharge/discharge product')
    p.add_argument('--ref-bankfull', required=True, help='Reference bankfull product')
    p.add_argument('--audit-bankfull', default=None,
                   help='Optional third bankfull product: the one the audit numbers in '
                        'section 2.4 were measured on. Reported both over all its valid '
                        'cells and restricted to the active domain, because the audit '
                        'figures were taken over all of them.')
    p.add_argument('--domain', required=True, help='VIC domain NetCDF (mask, area)')
    p.add_argument('--outdir', required=True, help='Directory for the QA outputs')
    p.add_argument('--tag', default='qa', help='Prefix for the output file names')
    p.add_argument('--recharge-var', default='OUT_GWRECHARGE')
    p.add_argument('--discharge-var', default='OUT_DISCHARGE')
    p.add_argument('--bankfull-var', default='bankfull_discharge')
    p.add_argument('--period-label', default=None,
                   help='Period shown in the figure titles; default: the "period" '
                        'global attribute of the new product, else its file name')
    p.add_argument('--no-figures', action='store_true', help='Skip the Cartopy maps')
    return p.parse_args()


def get(path, var):
    da = xr.open_dataset(path)[var]
    return da.squeeze(drop=True)


def field_stats(v, inside):
    outside = ~inside
    nan = np.isnan(v)
    with np.errstate(invalid='ignore'):
        neg, zero = v < 0, v == 0
    vin = v[inside]
    return {
        'n_active_cells': int(inside.sum()),
        'n_inactive_cells': int(outside.sum()),
        'n_nan_in_domain': int((nan & inside).sum()),
        'n_negative_in_domain': int((neg & inside).sum()),
        'n_zero_in_domain': int((zero & inside).sum()),
        'n_nan_outside_domain': int((nan & outside).sum()),
        'nan_outside_equals_inactive': bool(int((nan & outside).sum()) == int(outside.sum())),
        'min_in_domain': float(np.nanmin(vin)),
        'max_in_domain': float(np.nanmax(vin)),
        'p05_in_domain': float(np.nanpercentile(vin, 5)),
        'p50_in_domain': float(np.nanpercentile(vin, 50)),
        'p95_in_domain': float(np.nanpercentile(vin, 95)),
        'mean_in_domain': float(np.nanmean(vin)),
    }


def area_weighted_mean(v, inside, area):
    ok = inside & ~np.isnan(v)
    return float(np.sum(v[ok] * area[ok]) / np.sum(area[ok]))


def river_outlets(new_q, ref_q, lat, lon):
    """Cell of maximum mean discharge inside each lower-course box."""
    rows = []
    for name, (la0, la1, lo0, lo1) in RIVER_BOXES.items():
        i = np.where((lat >= la0) & (lat <= la1))[0]
        j = np.where((lon >= lo0) & (lon <= lo1))[0]
        if i.size == 0 or j.size == 0:
            continue
        row = {'river': name, 'box': [la0, la1, lo0, lo1]}
        for label, q in (('new', new_q), ('ref', ref_q)):
            sub = q[np.ix_(i, j)]
            if np.all(np.isnan(sub)):
                row['%s_q_m3s' % label] = None
                continue
            k = np.unravel_index(np.nanargmax(sub), sub.shape)
            row['%s_q_m3s' % label] = float(sub[k])
            row['%s_lat' % label] = float(lat[i[k[0]]])
            row['%s_lon' % label] = float(lon[j[k[1]]])
        a, b = row.get('new_q_m3s'), row.get('ref_q_m3s')
        if a is not None and b is not None and b != 0:
            row['ratio_new_over_ref'] = float(a / b)
            row['same_cell'] = bool(row['new_lat'] == row['ref_lat']
                                    and row['new_lon'] == row['ref_lon'])
        rows.append(row)
    return rows


def bankfull_diag(qb, qm, inside):
    """Global and per-magnitude-class Qbank / Qmean diagnostics.

    `inside` selects the cells to report on: pass the active-domain mask for
    the product as the steady state will use it, or an all-True mask to
    reproduce a figure that was measured over every valid cell.
    """
    both = inside & ~np.isnan(qb) & ~np.isnan(qm)
    with np.errstate(invalid='ignore', divide='ignore'):
        below = both & (qb < qm)
        ratio = np.full(qb.shape, np.nan)
        ok = both & (qm > 0.01)
        ratio[ok] = qb[ok] / qm[ok]
    out = {
        'n_valid_cells': int(both.sum()),
        'n_zero_bankfull_cells': int(np.sum(both & (qb == 0))),
        'n_qbank_below_qmean': int(below.sum()),
        'pct_qbank_below_qmean': float(100.0 * below.sum() / max(both.sum(), 1)),
        'n_ratio_cells': int(np.sum(~np.isnan(ratio))),
        'ratio_p05': float(np.nanpercentile(ratio, 5)),
        'ratio_p50': float(np.nanpercentile(ratio, 50)),
        'ratio_p95': float(np.nanpercentile(ratio, 95)),
        'qbank_max_m3s': float(np.nanmax(qb[both])),
        'by_qmean_class': [],
    }
    for lo, hi in zip(QMEAN_EDGES[:-1], QMEAN_EDGES[1:]):
        sel = both & (qm > lo) & (qm <= hi) if lo > 0 else both & (qm >= 0) & (qm <= hi)
        r = ratio[sel & ~np.isnan(ratio)]
        entry = {
            'qmean_gt': lo, 'qmean_le': None if np.isinf(hi) else hi,
            'n_cells': int(sel.sum()),
            'n_qbank_below_qmean': int(np.sum(sel & below)),
            'n_ratio_cells': int(r.size),
        }
        if r.size:
            entry.update({'ratio_p05': float(np.percentile(r, 5)),
                          'ratio_p50': float(np.percentile(r, 50)),
                          'ratio_p95': float(np.percentile(r, 95))})
        out['by_qmean_class'].append(entry)
    return out


def global_map(v, lat, lon, title, path, log=False, diverging=False, cmap=None,
               units=''):
    import cartopy.crs as ccrs
    fig = plt.figure(figsize=(13, 6.2))
    ax = plt.axes(projection=ccrs.PlateCarree())
    if log:
        d = np.where(np.isfinite(v) & (v > 0), v, np.nan)
        finite = d[np.isfinite(d)]
        if finite.size == 0:
            plt.close(fig)
            return None
        norm = LogNorm(vmin=max(np.percentile(finite, 1), 1e-4),
                       vmax=np.percentile(finite, 99.99))
        m = ax.pcolormesh(lon, lat, d, norm=norm, cmap=cmap or 'viridis',
                          transform=ccrs.PlateCarree(), shading='auto')
    elif diverging:
        finite = v[np.isfinite(v)]
        lim = float(np.percentile(np.abs(finite), 99)) if finite.size else 1.0
        lim = lim if lim > 0 else 1.0
        m = ax.pcolormesh(lon, lat, v, cmap=cmap or 'RdBu_r',
                          norm=TwoSlopeNorm(vmin=-lim, vcenter=0.0, vmax=lim),
                          transform=ccrs.PlateCarree(), shading='auto')
    else:
        finite = v[np.isfinite(v)]
        m = ax.pcolormesh(lon, lat, v, cmap=cmap or 'YlGnBu',
                          vmin=0, vmax=float(np.percentile(finite, 99)) if finite.size else 1,
                          transform=ccrs.PlateCarree(), shading='auto')
    try:
        ax.coastlines(resolution='110m', linewidth=0.4, color='0.3')
    except Exception as exc:                                       # offline
        print('coastlines unavailable (%s); map drawn without them' % exc)
    ax.set_global()
    ax.set_title(title, fontsize=12)
    cb = fig.colorbar(m, ax=ax, orientation='vertical', shrink=0.75, pad=0.02,
                      extend='both')
    cb.set_label(units)
    fig.tight_layout()
    fig.savefig(path, dpi=130, bbox_inches='tight')
    plt.close(fig)
    print('figure ->', path, flush=True)
    return path


def md_table(headers, rows):
    out = ['| ' + ' | '.join(headers) + ' |',
           '| ' + ' | '.join(['---'] * len(headers)) + ' |']
    for r in rows:
        out.append('| ' + ' | '.join(r) + ' |')
    return '\n'.join(out)


def fmt(x, n=3):
    if x is None:
        return '-'
    if isinstance(x, bool):
        return 'yes' if x else 'NO'
    if isinstance(x, int):
        return '{:,}'.format(x)
    if not np.isfinite(x):
        return 'nan'
    if x != 0 and (abs(x) >= 1e5 or abs(x) < 1e-3):
        return '{:.{}e}'.format(x, n)
    return '{:,.{}f}'.format(x, n)


def main():
    args = parse_args()
    os.makedirs(args.outdir, exist_ok=True)

    dom = xr.open_dataset(args.domain)
    lat = dom['lat'].values
    lon = dom['lon'].values
    mask = dom['mask'].values
    inside = mask == 1
    area = dom['area'].values.astype(np.float64)

    fields = {
        'new_recharge': get(args.new_mean, args.recharge_var),
        'new_discharge': get(args.new_mean, args.discharge_var),
        'new_bankfull': get(args.new_bankfull, args.bankfull_var),
        'ref_recharge': get(args.ref_mean, args.recharge_var),
        'ref_discharge': get(args.ref_mean, args.discharge_var),
        'ref_bankfull': get(args.ref_bankfull, args.bankfull_var),
    }
    for k, da in fields.items():
        if da.shape != (lat.size, lon.size):
            raise SystemExit('ERROR: %s has shape %s, domain is %s'
                             % (k, da.shape, (lat.size, lon.size)))
        if not np.allclose(da['lat'].values, lat, atol=1e-3):
            raise SystemExit('ERROR: %s latitude does not match the domain' % k)
    v = {k: da.values.astype(np.float64) for k, da in fields.items()}

    qa = {
        'script': os.path.basename(__file__),
        'created_utc': datetime.now(timezone.utc).isoformat(),
        'inputs': {'new_mean': args.new_mean, 'new_bankfull': args.new_bankfull,
                   'ref_mean': args.ref_mean, 'ref_bankfull': args.ref_bankfull,
                   'domain': args.domain},
        'audit_reference_values': AUDIT,
        'fields': {k: field_stats(v[k], inside) for k in v},
    }

    # ---- recharge ---------------------------------------------------------
    dr = v['new_recharge'] - v['ref_recharge']
    qa['recharge'] = {
        'new_area_weighted_mean_mm_yr': area_weighted_mean(v['new_recharge'], inside, area),
        'ref_area_weighted_mean_mm_yr': area_weighted_mean(v['ref_recharge'], inside, area),
        'audit_reference_mm_yr': AUDIT['recharge_global_mean_mm_yr'],
        'diff_area_weighted_mean_mm_yr': area_weighted_mean(dr, inside, area),
        'diff_p05': float(np.nanpercentile(dr[inside], 5)),
        'diff_p50': float(np.nanpercentile(dr[inside], 50)),
        'diff_p95': float(np.nanpercentile(dr[inside], 95)),
        'n_cells_diff_gt_50mm': int(np.sum(inside & (np.abs(dr) > 50))),
    }
    # Audit section 2.2 quotes ~227 mm/yr. That is the UNWEIGHTED mean over
    # every valid cell of the placeholder, not the area-weighted mean over the
    # active domain (243.97 mm/yr), so both are reported: only the first is
    # comparable with the number in the document.
    qa['recharge']['new_unweighted_mean_all_valid_mm_yr'] = float(np.nanmean(v['new_recharge']))
    qa['recharge']['ref_unweighted_mean_all_valid_mm_yr'] = float(np.nanmean(v['ref_recharge']))
    qa['recharge']['new_unweighted_mean_in_domain_mm_yr'] = float(np.nanmean(v['new_recharge'][inside]))
    qa['recharge']['ref_unweighted_mean_in_domain_mm_yr'] = float(np.nanmean(v['ref_recharge'][inside]))
    qa['recharge']['new_over_ref'] = (
        qa['recharge']['new_area_weighted_mean_mm_yr']
        / qa['recharge']['ref_area_weighted_mean_mm_yr'])

    # ---- large inland water bodies ----------------------------------------
    lakes = []
    for name, (la0, la1, lo0, lo1) in LAKE_BOXES.items():
        i = np.where((lat >= la0) & (lat <= la1))[0]
        j = np.where((lon >= lo0) & (lon <= lo1))[0]
        sel = np.zeros_like(inside)
        sel[np.ix_(i, j)] = True
        sel &= inside
        n = int(sel.sum())
        if not n:
            continue
        rn, rr = v['new_recharge'][sel], v['ref_recharge'][sel]
        lakes.append({
            'window': name, 'box': [la0, la1, lo0, lo1], 'n_active_cells': n,
            'new_recharge_p50': float(np.nanpercentile(rn, 50)),
            'new_recharge_p95': float(np.nanpercentile(rn, 95)),
            'new_recharge_max': float(np.nanmax(rn)),
            'ref_recharge_p50': float(np.nanpercentile(rr, 50)),
            'n_new_recharge_gt_400mm': int(np.sum(rn > 400)),
            'n_ref_recharge_gt_400mm': int(np.sum(rr > 400)),
        })
    qa['inland_water_windows'] = lakes

    # ---- discharge --------------------------------------------------------
    qa['river_outlets'] = river_outlets(v['new_discharge'], v['ref_discharge'], lat, lon)

    # ---- bankfull ---------------------------------------------------------
    qa['bankfull_new'] = bankfull_diag(v['new_bankfull'], v['new_discharge'], inside)
    qa['bankfull_ref'] = bankfull_diag(v['ref_bankfull'], v['ref_discharge'], inside)

    # The audit numbers were measured over every valid cell of a product whose
    # land mask is wider than the active domain, so the same product is
    # reported both ways: that is what tells a coverage difference apart from
    # a hydrological one.
    if args.audit_bankfull:
        aqb = get(args.audit_bankfull, args.bankfull_var).values.astype(np.float64)
        try:
            aqm = get(args.audit_bankfull, 'mean_discharge').values.astype(np.float64)
            qm_src = 'mean_discharge inside the same product'
        except KeyError:
            aqm = v['ref_discharge']
            qm_src = 'reference DISCHARGE_INPUT'
        allcells = np.ones_like(inside, dtype=bool)
        qa['bankfull_audit_product'] = {
            'path': args.audit_bankfull,
            'qmean_source': qm_src,
            'n_valid_cells_total': int(np.sum(~np.isnan(aqb))),
            'n_valid_cells_in_domain': int(np.sum(~np.isnan(aqb) & inside)),
            'n_valid_cells_outside_domain': int(np.sum(~np.isnan(aqb) & ~inside)),
            'over_all_valid_cells': bankfull_diag(aqb, aqm, allcells),
            'over_active_domain': bankfull_diag(aqb, aqm, inside),
        }

    # ---- daily vs monthly mean discharge cross-check -----------------------
    try:
        qmean_daily = get(args.new_bankfull, 'mean_discharge').values.astype(np.float64)
        d = qmean_daily - v['new_discharge']
        ok = inside & np.isfinite(d) & (v['new_discharge'] > 0.01)
        rel = d[ok] / v['new_discharge'][ok]
        qa['daily_vs_monthly_mean_discharge'] = {
            'note': ('mean_discharge inside the bankfull product is the mean over '
                     'all days; DISCHARGE_INPUT is the unweighted mean over months'),
            'n_cells_compared': int(ok.sum()),
            'rel_diff_p05': float(np.percentile(rel, 5)),
            'rel_diff_p50': float(np.percentile(rel, 50)),
            'rel_diff_p95': float(np.percentile(rel, 95)),
            'max_abs_rel_diff': float(np.max(np.abs(rel))),
        }
    except KeyError:
        qa['daily_vs_monthly_mean_discharge'] = {'note': 'mean_discharge not in the bankfull product'}

    # ---- figures ----------------------------------------------------------
    figs = {}
    if not args.no_figures:
        pre = os.path.join(args.outdir, args.tag)
        # Titles carry the period the product itself declares, so a figure can
        # never claim a period the data does not have.
        mean_ds = xr.open_dataset(args.new_mean)
        bank_ds = xr.open_dataset(args.new_bankfull)
        period = (args.period_label or mean_ds.attrs.get('period')
                  or os.path.basename(args.new_mean))
        bank_period = (args.period_label
                       or bank_ds[args.bankfull_var].attrs.get('source_years')
                       or os.path.basename(args.new_bankfull))
        arm = mean_ds.attrs.get('gwm_arm')
        arm_txt = ' (GWM=%s)' % arm if arm else ''
        ref_period = (xr.open_dataset(args.ref_mean).attrs.get('period')
                      or os.path.basename(args.ref_mean))
        figs['recharge'] = global_map(
            np.where(inside, v['new_recharge'], np.nan), lat, lon,
            'VIC-WUR groundwater recharge, %s mean%s' % (period, arm_txt),
            pre + '_recharge.png', units='mm/year')
        figs['discharge'] = global_map(
            np.where(inside, v['new_discharge'], np.nan), lat, lon,
            'VIC-WUR mean routed discharge, %s (log scale)' % period,
            pre + '_discharge.png', log=True, cmap='viridis', units='m3/s')
        figs['bankfull'] = global_map(
            np.where(inside, v['new_bankfull'], np.nan), lat, lon,
            'Bankfull discharge Q(RP=1.5), %s daily AMS (log scale)' % bank_period,
            pre + '_bankfull.png', log=True, cmap='magma', units='m3/s')
        figs['recharge_diff'] = global_map(
            np.where(inside, dr, np.nan), lat, lon,
            'Recharge difference: %s minus %s' % (period, ref_period),
            pre + '_recharge_diff.png', diverging=True, units='mm/year')
    qa['figures'] = figs

    json_path = os.path.join(args.outdir, '%s_qa.json' % args.tag)
    with open(json_path, 'w') as f:
        json.dump(qa, f, indent=2)
    print('QA JSON ->', json_path, flush=True)

    # ---- markdown ---------------------------------------------------------
    L = ['# MODFLOW steady-state input QA — %s' % args.tag, '',
         'Generated %s by `%s`.' % (qa['created_utc'], qa['script']), '',
         '- new mean product: `%s`' % args.new_mean,
         '- new bankfull product: `%s`' % args.new_bankfull,
         '- reference mean product: `%s`' % args.ref_mean,
         '- reference bankfull product: `%s`' % args.ref_bankfull,
         '- domain: `%s` (%s active cells)' % (args.domain, fmt(int(inside.sum()))), '',
         '## 1. Field integrity on the active domain', '']
    rows = []
    for k in ('new_recharge', 'new_discharge', 'new_bankfull',
              'ref_recharge', 'ref_discharge', 'ref_bankfull'):
        s = qa['fields'][k]
        rows.append([k, fmt(s['n_nan_in_domain']), fmt(s['n_negative_in_domain']),
                     fmt(s['n_zero_in_domain']), fmt(s['n_nan_outside_domain']),
                     fmt(s['nan_outside_equals_inactive']),
                     fmt(s['p05_in_domain']), fmt(s['p50_in_domain']),
                     fmt(s['p95_in_domain']), fmt(s['max_in_domain'])])
    L += [md_table(['field', 'NaN in', 'neg in', 'zero in', 'NaN out',
                    'NaN out == inactive', 'p5', 'p50', 'p95', 'max'], rows), '']

    r = qa['recharge']
    L += ['## 2. Recharge', '',
          md_table(['quantity', 'value'], [
              ['new area-weighted global mean', '%s mm/yr' % fmt(r['new_area_weighted_mean_mm_yr'], 1)],
              ['reference area-weighted global mean', '%s mm/yr' % fmt(r['ref_area_weighted_mean_mm_yr'], 1)],
              ['new unweighted mean, all valid cells', '%s mm/yr' % fmt(r['new_unweighted_mean_all_valid_mm_yr'], 1)],
              ['reference unweighted mean, all valid cells', '%s mm/yr' % fmt(r['ref_unweighted_mean_all_valid_mm_yr'], 1)],
              ['audit reference (section 2.2, unweighted, all valid cells)', '%s mm/yr' % fmt(r['audit_reference_mm_yr'], 1)],
              ['new unweighted mean, active domain', '%s mm/yr' % fmt(r['new_unweighted_mean_in_domain_mm_yr'], 1)],
              ['reference unweighted mean, active domain', '%s mm/yr' % fmt(r['ref_unweighted_mean_in_domain_mm_yr'], 1)],
              ['new / reference', fmt(r['new_over_ref'], 3)],
              ['area-weighted mean difference', '%s mm/yr' % fmt(r['diff_area_weighted_mean_mm_yr'], 1)],
              ['difference p5 / p50 / p95', '%s / %s / %s mm/yr' % (
                  fmt(r['diff_p05'], 1), fmt(r['diff_p50'], 1), fmt(r['diff_p95'], 1))],
              ['cells with |difference| > 50 mm/yr', fmt(r['n_cells_diff_gt_50mm'])],
          ]), '']

    if qa['inland_water_windows']:
        L += ['### 2a. Recharge over large inland water bodies', '',
              'The natural-line bundle has no open-water class, so lakes are '
              'parameterised as bare soil and carry a land-like recharge. These '
              'cells are active in the domain and are passed through unchanged; '
              'what the RCH package should do with them is a science decision.', '']
        rows = [[w['window'], fmt(w['n_active_cells']), fmt(w['new_recharge_p50'], 1),
                 fmt(w['new_recharge_p95'], 1), fmt(w['new_recharge_max'], 1),
                 fmt(w['ref_recharge_p50'], 1), fmt(w['n_new_recharge_gt_400mm']),
                 fmt(w['n_ref_recharge_gt_400mm'])]
                for w in qa['inland_water_windows']]
        L += [md_table(['window', 'active cells', 'new p50', 'new p95', 'new max',
                        'ref p50', 'new > 400 mm/yr', 'ref > 400 mm/yr'], rows), '']

    L += ['## 3. Mean discharge on the major rivers', '',
          'Cell of maximum mean discharge inside a generous box over the lower '
          'course of each river, located independently in each product. Not a '
          'gauged-station comparison: some basins are routed well short of '
          'their real mouth, so read the located lat/lon alongside the value.', '']
    rows = []
    for o in qa['river_outlets']:
        rows.append([o['river'], fmt(o.get('new_q_m3s'), 1), fmt(o.get('ref_q_m3s'), 1),
                     fmt(o.get('ratio_new_over_ref'), 3),
                     fmt(o.get('same_cell')),
                     '%s, %s' % (fmt(o.get('new_lat'), 3), fmt(o.get('new_lon'), 3))])
    L += [md_table(['river', 'new (m3/s)', 'reference (m3/s)', 'new/ref',
                    'same cell', 'new cell lat, lon'], rows), '']

    L += ['## 4. Bankfull discharge', '']
    rows = []
    for label, key in (('new', 'bankfull_new'), ('reference', 'bankfull_ref')):
        b = qa[key]
        rows.append([label, fmt(b['ratio_p05'], 2), fmt(b['ratio_p50'], 2),
                     fmt(b['ratio_p95'], 2), fmt(b['pct_qbank_below_qmean'], 3),
                     fmt(b['n_qbank_below_qmean']), fmt(b['n_zero_bankfull_cells']),
                     fmt(b['qbank_max_m3s'], 1)])
    a = AUDIT
    rows.append(['audit (section 2.4)', fmt(a['ratio_qbank_qmean_p05'], 2),
                 fmt(a['ratio_qbank_qmean_median'], 2), fmt(a['ratio_qbank_qmean_p95'], 2),
                 fmt(a['pct_qbank_below_qmean'], 3), '-',
                 fmt(a['n_zero_bankfull_cells']), '-'])
    ab = qa.get('bankfull_audit_product')
    if ab:
        for label, key in (('audit product, all valid cells', 'over_all_valid_cells'),
                           ('audit product, active domain only', 'over_active_domain')):
            b = ab[key]
            rows.append([label, fmt(b['ratio_p05'], 2), fmt(b['ratio_p50'], 2),
                         fmt(b['ratio_p95'], 2), fmt(b['pct_qbank_below_qmean'], 4),
                         fmt(b['n_qbank_below_qmean']), fmt(b['n_zero_bankfull_cells']),
                         fmt(b['qbank_max_m3s'], 1)])
    L += [md_table(['product', 'ratio p5', 'ratio p50', 'ratio p95',
                    '% Qbank<Qmean', 'n Qbank<Qmean', 'n zero bankfull',
                    'max Qbank (m3/s)'], rows), '',
          ('The audit row quotes `%s`, measured over every valid cell of a '
           'product whose land mask reaches %s cells beyond the active domain. '
           'The row below it restricts the same product to the domain, which is '
           'the only comparison the steady state cares about.'
           % (os.path.basename(ab['path']), fmt(ab['n_valid_cells_outside_domain']))
           if ab else ''), '',
          '### 4a. Qbank/Qmean stratified by mean discharge (new product)', '',
          'The global median hides a strong size dependence; this is the graded '
          'diagnostic the audit asks for instead of a single number.', '']
    rows = []
    for c in qa['bankfull_new']['by_qmean_class']:
        lab = '%s < Qmean <= %s' % (fmt(c['qmean_gt'], 3),
                                    'inf' if c['qmean_le'] is None else fmt(c['qmean_le'], 3))
        rows.append([lab, fmt(c['n_cells']), fmt(c.get('ratio_p05'), 2),
                     fmt(c.get('ratio_p50'), 2), fmt(c.get('ratio_p95'), 2),
                     fmt(c['n_qbank_below_qmean'])])
    L += [md_table(['Qmean class (m3/s)', 'n cells', 'ratio p5', 'ratio p50',
                    'ratio p95', 'n Qbank<Qmean'], rows), '']

    d = qa['daily_vs_monthly_mean_discharge']
    if 'n_cells_compared' in d:
        L += ['## 5. Cross-check: daily-mean vs monthly-mean discharge', '',
              d['note'], '',
              md_table(['quantity', 'value'], [
                  ['cells compared (Qmean > 0.01 m3/s)', fmt(d['n_cells_compared'])],
                  ['relative difference p5 / p50 / p95', '%s / %s / %s' % (
                      fmt(d['rel_diff_p05'], 5), fmt(d['rel_diff_p50'], 5),
                      fmt(d['rel_diff_p95'], 5))],
                  ['max |relative difference|', fmt(d['max_abs_rel_diff'], 5)],
              ]), '']

    if figs:
        L += ['## 6. Figures', '']
        for k, p in figs.items():
            if p:
                L.append('- %s: `%s`' % (k, os.path.basename(p)))
        L.append('')

    md_path = os.path.join(args.outdir, '%s_qa.md' % args.tag)
    with open(md_path, 'w') as f:
        f.write('\n'.join(L))
    print('QA markdown ->', md_path, flush=True)


if __name__ == '__main__':
    main()
