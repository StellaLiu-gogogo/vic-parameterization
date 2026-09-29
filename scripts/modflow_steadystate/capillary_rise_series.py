#!/usr/bin/env python
"""Monthly totals of the capillary rise a coupled FOC run returned to VIC.

One pass over the driver's export (`global_<mode>_foc_capillary_rise.nc`,
one time step per month), keeping scalars only: global volume (km3/month),
domain-mean depth, cells > 0, mean and max over active cells, and the volume
per 10-degree latitude band. Writes a CSV and a two-panel figure.

Usage example:
    python capillary_rise_series.py --export .../global_nat_foc_capillary_rise.nc \
        --domain vic_global_5min_domain_nogl.nc --outdir accept --tag cplfoc10yr
"""
import argparse
import csv
import os

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import netCDF4 as nc
import numpy as np
import xarray as xr


def parse_args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--export', required=True)
    p.add_argument('--domain', required=True)
    p.add_argument('--outdir', required=True)
    p.add_argument('--tag', default='cplfoc')
    return p.parse_args()


def main():
    a = parse_args()
    os.makedirs(a.outdir, exist_ok=True)
    dom = xr.open_dataset(a.domain)
    lat = dom['lat'].values
    land = np.nan_to_num(dom['mask'].values) == 1
    area = dom['area'].values.astype(np.float64)
    land_area = area[land].sum()
    lat2 = np.broadcast_to(lat[:, None], land.shape)
    bands = list(range(-60, 90, 10))
    band_masks = [(lat2 >= b) & (lat2 < b + 10) & land for b in bands]
    rows = []
    with nc.Dataset(a.export) as ds:
        t = ds.variables['time']
        times = nc.num2date(t[:], t.units, getattr(t, 'calendar', 'standard'))
        var = ds.variables['capillary_rise']
        for i, d in enumerate(times):
            f = np.array(var[i], dtype=np.float64)
            f = np.where(land & np.isfinite(f), f, 0.0)
            vol = f / 1000.0 * area                                   # m3
            pos = f > 0
            r = {'month': '%04d-%02d' % (d.year, d.month), 'volume_km3': vol.sum() / 1e9,
                 'domain_mean_mm': vol.sum() / land_area * 1000.0, 'cells_gt_0': int(pos.sum()),
                 'active_mean_mm': float(f[pos].mean()) if pos.any() else 0.0, 'max_mm': float(f.max())}
            for b, m in zip(bands, band_masks):
                r['band_%d_km3' % b] = vol[m].sum() / 1e9
            rows.append(r)
            print('%s  %.3f km3  cells %s  max %.2f' % (r['month'], r['volume_km3'], format(r['cells_gt_0'], ','), r['max_mm']), flush=True)
    out_csv = os.path.join(a.outdir, a.tag + '_capillary_series.csv')
    with open(out_csv, 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    months = [r['month'] for r in rows]
    x = np.arange(len(rows))
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(14, 8), sharex=True)
    ax1.plot(x, [r['volume_km3'] for r in rows], color='tab:blue', label='global volume')
    ax1.set_ylabel('km3 / month'); ax1.grid(alpha=0.3)
    ax1b = ax1.twinx(); ax1b.plot(x, [r['cells_gt_0'] / 1000 for r in rows], color='tab:orange', label='cells > 0 (thousands)')
    ax1b.set_ylabel('cells > 0  [10^3]')
    ax1.set_title('Capillary rise returned to VIC: %s' % os.path.basename(a.export))
    h1, l1 = ax1.get_legend_handles_labels(); h2, l2 = ax1b.get_legend_handles_labels(); ax1.legend(h1 + h2, l1 + l2, loc='upper left', fontsize=8)
    for b in bands:
        y = [r['band_%d_km3' % b] for r in rows]
        if max(y) > 0.05:
            ax2.plot(x, y, label='%d..%d' % (b, b + 10), linewidth=1)
    ax2.set_ylabel('km3 / month per 10-deg band'); ax2.grid(alpha=0.3); ax2.legend(fontsize=7, ncol=4)
    ax2.set_xticks(x[::12]); ax2.set_xticklabels([months[i] for i in x[::12]], rotation=45)
    out_png = os.path.join(a.outdir, a.tag + '_capillary_series.png')
    fig.tight_layout(); fig.savefig(out_png, dpi=120)
    v = np.array([r['volume_km3'] for r in rows])
    print('\n%d months; volume km3/month mean %.3f min %.3f max %.3f; first-year mean %.3f last-year mean %.3f; max cell %.2f mm/month'
          % (len(rows), v.mean(), v.min(), v.max(), v[:12].mean(), v[-12:].mean(), max(r['max_mm'] for r in rows)))
    print('->', out_csv, out_png)


if __name__ == '__main__':
    main()
