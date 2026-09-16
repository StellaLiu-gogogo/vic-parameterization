#!/usr/bin/env python
"""Maps and totals of the capillary rise the coupled FOC driver returned to VIC.

Reads the driver's export (`global_<mode>_foc_capillary_rise.nc`, mm/month per
month) and draws, on a lat/lon map with coastlines and country borders, each
month and the multi-month mean; a second figure shows the volume per 5-degree
latitude band and the cumulative share. Totals (global volume in km3/month,
domain mean, mean over active cells, cells > 0, and the ceiling if every
registered EVT cell drew its full rate) are printed, put in the panel titles
and written to a CSV beside the figures. Cell areas come from the domain file.

Usage example:
    python plot_capillary_rise_maps.py --export global_nat_foc_capillary_rise.nc \
        --domain vic_global_5min_domain_nogl.nc --capillary capillary_rise_oc_v2.nc \
        --outdir docs/figures/modflow_foc --prefix cpr_39e21ff5
"""
import argparse
import calendar
import csv
import os

import matplotlib
matplotlib.use('Agg')
import cartopy.crs as ccrs
import cartopy.feature as cfeature
import matplotlib.colors as mcolors
import matplotlib.pyplot as plt
import netCDF4 as nc
import numpy as np
import xarray as xr


def parse_args():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--export', required=True, help="driver export: capillary_rise(time, lat, lon) in mm/month")
    p.add_argument('--domain', required=True, help='VIC domain file (mask, area, lat, lon)')
    p.add_argument('--capillary', default=None, help='parameter file used (for the full-rate ceiling)')
    p.add_argument('--outdir', required=True)
    p.add_argument('--prefix', default='capillary_rise')
    p.add_argument('--vmax', type=float, default=10.0, help='colour scale top, mm/month (log scale from 0.01)')
    p.add_argument('--step', type=int, default=1, help='plot every n-th 5-arcmin cell in the left column')
    p.add_argument('--agg', type=int, default=12, help='cells per side aggregated in the right column (12 -> 1 degree)')
    return p.parse_args()


def aggregate(field, area, land, k):
    """Area-weighted mean depth over k x k blocks, zeros included (mm/month over the coarse cell)."""
    v = np.where(land & np.isfinite(field), field, 0.0) * area
    a = np.where(land, area, 0.0)
    ny, nx = (field.shape[0] // k) * k, (field.shape[1] // k) * k
    vs = v[:ny, :nx].reshape(ny // k, k, nx // k, k).sum(axis=(1, 3))
    as_ = a[:ny, :nx].reshape(ny // k, k, nx // k, k).sum(axis=(1, 3))
    with np.errstate(invalid='ignore', divide='ignore'):
        out = np.where(as_ > 0, vs / as_, np.nan)
    return out


def add_map(ax, lat, lon, field, title, norm, cmap, step):
    ax.set_extent([-180, 180, -56, 84], crs=ccrs.PlateCarree())
    ax.add_feature(cfeature.LAND, facecolor='#f2f2f2', zorder=0)
    ax.add_feature(cfeature.OCEAN, facecolor='#dfe9f3', zorder=0)
    m = ax.pcolormesh(lon[::step], lat[::step], np.ma.masked_invalid(field[::step, ::step]),
                      transform=ccrs.PlateCarree(), cmap=cmap, norm=norm, shading='nearest', rasterized=True, zorder=1)
    ax.add_feature(cfeature.COASTLINE.with_scale('50m'), linewidth=0.4, zorder=2)
    ax.add_feature(cfeature.BORDERS.with_scale('50m'), linewidth=0.3, edgecolor='0.35', zorder=2)
    gl = ax.gridlines(draw_labels=True, linewidth=0.2, color='0.6', xlocs=range(-180, 181, 60), ylocs=range(-60, 91, 30))
    gl.top_labels = gl.right_labels = False
    gl.xlabel_style = gl.ylabel_style = {'size': 7}
    ax.set_title(title, fontsize=8, loc='left')
    return m


def main():
    args = parse_args()
    os.makedirs(args.outdir, exist_ok=True)
    dom = xr.open_dataset(args.domain)
    lat, lon = dom['lat'].values, dom['lon'].values
    land = np.nan_to_num(dom['mask'].values) == 1
    area = dom['area'].values.astype(np.float64)                # m2
    land_area = float(area[land].sum())

    with nc.Dataset(args.export) as ds:
        t = ds.variables['time']
        times = nc.num2date(t[:], t.units, getattr(t, 'calendar', 'standard'))
        cpr = np.array(ds.variables['capillary_rise'][:], dtype=np.float64)   # (time, lat, lon)
    months = ['%04d-%02d' % (d.year, d.month) for d in times]
    cpr = np.where(land[None], cpr, np.nan)

    ceiling = None
    if args.capillary:
        cap = xr.open_dataset(args.capillary)
        r = cap['cprate_physical'].values if 'cprate_physical' in cap else cap['cprate'].values
        reg = land & np.isfinite(r) & (r != 0) & np.isfinite(cap['cpdistinct'].values) & np.isfinite(cap['cpsurface'].values)
        ceiling = {'cells': int(reg.sum()), 'rate_m_day': np.where(reg, r, 0.0)}

    rows = []
    def totals(field, label, days):
        pos = land & (field > 0)
        vol = float(np.nansum(np.where(land, field, 0.0) / 1000.0 * area))      # m3/month
        rec = {'month': label, 'cells_gt_0': int(pos.sum()),
               'volume_km3_month': vol / 1e9,
               'domain_mean_mm_month': vol / land_area * 1000.0,
               'active_mean_mm_month': float(np.mean(field[pos])) if pos.any() else 0.0,
               'active_median_mm_month': float(np.median(field[pos])) if pos.any() else 0.0,
               'max_mm_month': float(np.nanmax(field)) if pos.any() else 0.0}
        if ceiling is not None and days:
            rec['ceiling_km3_month_all_evt_cells_full_rate'] = float(np.sum(ceiling['rate_m_day'] * days * area)) / 1e9
        rows.append(rec)
        return rec

    fields, labels = [], []
    for i, m in enumerate(months):
        y, mo = int(m[:4]), int(m[5:7])
        fields.append(cpr[i]); labels.append(m)
        totals(cpr[i], m, calendar.monthrange(y, mo)[1])
    mean = np.nanmean(cpr, axis=0)
    fields.append(mean); labels.append('mean %s..%s' % (months[0], months[-1]))
    totals(mean, labels[-1], None)

    # ---- figure 1: maps, one row per field: 5-arcmin cells (left), 1-degree area-weighted mean (right) -----
    n = len(fields)
    k = args.agg
    lat_c = lat[:(len(lat) // k) * k].reshape(-1, k).mean(axis=1)
    lon_c = lon[:(len(lon) // k) * k].reshape(-1, k).mean(axis=1)
    fig, axs = plt.subplots(n, 2, figsize=(17, 4.0 * n), subplot_kw={'projection': ccrs.PlateCarree()})
    axs = np.atleast_2d(axs)
    norm = mcolors.LogNorm(vmin=0.01, vmax=args.vmax)
    cmap = plt.get_cmap('viridis_r').copy(); cmap.set_bad(alpha=0)
    norm_c = mcolors.LogNorm(vmin=0.001, vmax=args.vmax / 2)
    cmap_c = plt.get_cmap('YlGnBu').copy(); cmap_c.set_bad(alpha=0)
    for i, (f, lab, rec) in enumerate(zip(fields, labels, rows)):
        t1 = ('%s  |  5-arcmin cells with capillary rise: %s\n'
              'total %.2f km3/month,  domain mean %.3f mm/month,  mean over active cells %.2f mm/month,  max %.1f mm/month'
              % (lab, format(rec['cells_gt_0'], ','), rec['volume_km3_month'], rec['domain_mean_mm_month'],
                 rec['active_mean_mm_month'], rec['max_mm_month']))
        m1 = add_map(axs[i, 0], lat, lon, np.where(f > 0, f, np.nan), t1, norm, cmap, args.step)
        agg = aggregate(f, area, land, k)
        agg = np.where(agg > 0, agg, np.nan)
        t2 = ('%s  |  aggregated to %d degree, area-weighted mean over the whole coarse cell (zeros included)\n'
              'same total %.2f km3/month; %d coarse cells > 0.1 mm/month, %d > 1 mm/month'
              % (lab, k // 12, rec['volume_km3_month'], int(np.nansum(agg > 0.1)), int(np.nansum(agg > 1.0))))
        m2 = add_map(axs[i, 1], lat_c, lon_c, agg, t2, norm_c, cmap_c, 1)
    fig.subplots_adjust(left=0.03, right=0.99, top=0.95, bottom=0.07, wspace=0.06, hspace=0.28)
    cax1 = fig.add_axes([0.06, 0.03, 0.40, 0.012]); cax2 = fig.add_axes([0.54, 0.03, 0.40, 0.012])
    fig.colorbar(m1, cax=cax1, orientation='horizontal').set_label('5-arcmin cell: capillary rise into VIC layer 3  [mm/month, log]', fontsize=9)
    fig.colorbar(m2, cax=cax2, orientation='horizontal').set_label('1-degree cell: area-weighted mean  [mm/month, log]', fontsize=9)
    fig.suptitle('Coupled FOC capillary rise returned to VIC  (%s)' % os.path.basename(args.export), fontsize=11, y=0.985)
    out1 = os.path.join(args.outdir, args.prefix + '_maps.png')
    fig.savefig(out1, dpi=130); plt.close(fig)
    print('->', out1)

    # ---- figure 2: zonal volumes --------------------------------------------------------
    edges = np.arange(-60, 91, 5)
    lat2 = np.broadcast_to(lat[:, None], land.shape)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))
    zon_rows = []
    for f, lab in zip(fields, labels):
        vol = np.where(land & (f > 0), f / 1000.0 * area, 0.0)
        z = np.array([vol[(lat2 >= a) & (lat2 < b)].sum() for a, b in zip(edges[:-1], edges[1:])]) / 1e9
        ax1.step(edges[:-1], z, where='post', label=lab, linewidth=1.8 if lab.startswith('mean') else 1.0)
        ax2.plot(edges[1:], np.cumsum(z) / z.sum() * 100 if z.sum() > 0 else np.zeros_like(z), label=lab)
        for a, v in zip(edges[:-1], z):
            zon_rows.append({'field': lab, 'lat_band_south_edge': int(a), 'volume_km3_month': float(v)})
    ax1.set_xlabel('latitude band (5 deg, south edge)'); ax1.set_ylabel('km3 / month'); ax1.set_title('Capillary rise volume per latitude band'); ax1.legend(fontsize=8); ax1.grid(alpha=0.3)
    ax2.set_xlabel('latitude'); ax2.set_ylabel('% of global volume south of latitude'); ax2.set_title('Cumulative share'); ax2.grid(alpha=0.3); ax2.legend(fontsize=8)
    out2 = os.path.join(args.outdir, args.prefix + '_zonal.png')
    fig.tight_layout(); fig.savefig(out2, dpi=130); plt.close(fig)
    print('->', out2)

    # ---- tables -----------------------------------------------------------------------------
    out3 = os.path.join(args.outdir, args.prefix + '_totals.csv')
    with open(out3, 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=sorted({k for r in rows for k in r}, key=lambda k: (k != 'month', k)))
        w.writeheader(); w.writerows(rows)
    out4 = os.path.join(args.outdir, args.prefix + '_zonal.csv')
    with open(out4, 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=['field', 'lat_band_south_edge', 'volume_km3_month']); w.writeheader(); w.writerows(zon_rows)
    print('->', out3, out4)
    print('\n%-22s %10s %14s %14s %14s %8s %14s' % ('month', 'cells>0', 'km3/month', 'domain mm/mo', 'active mm/mo', 'max', 'ceiling km3'))
    for r in rows:
        print('%-22s %10s %14.3f %14.4f %14.3f %8.2f %14s' % (r['month'], format(r['cells_gt_0'], ','), r['volume_km3_month'],
              r['domain_mean_mm_month'], r['active_mean_mm_month'], r['max_mm_month'],
              '%.1f' % r['ceiling_km3_month_all_evt_cells_full_rate'] if 'ceiling_km3_month_all_evt_cells_full_rate' in r else '-'))
    if ceiling:
        print('registered EVT cells in the parameter file: %s' % format(ceiling['cells'], ','))


if __name__ == '__main__':
    main()
