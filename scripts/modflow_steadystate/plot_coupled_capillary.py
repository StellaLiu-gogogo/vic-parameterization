#!/usr/bin/env python
"""Map the four fields of a coupled capillary-rise (FOC) parameter file.

The handover brief asks that `cpsurface`, `cprate`, `cpdistinct` be looked at
before the EVT package is switched on, because `get_cpr_param` accepts any
finite value silently. This draws them, plus `max_moist` per layer and, when a
second file is given, the per-layer difference of `max_moist` and `cpsurface`
between the two (new minus old). Output: PNGs in --outdir.

Usage example:
    python plot_coupled_capillary.py --file capillary_rise_oc_v2.nc \
        --compare capillary_rise_benchmark.nc --domain vic_global_5min_domain_nogl.nc \
        --outdir docs/figures/modflow_foc
"""
import argparse
import os

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import xarray as xr


def parse_args():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--file', required=True)
    p.add_argument('--compare', default=None, help='older file to difference against')
    p.add_argument('--domain', required=True)
    p.add_argument('--outdir', required=True)
    p.add_argument('--prefix', default='capillary')
    return p.parse_args()


def draw(ax, lat, lon, a, title, cmap, vmin=None, vmax=None, log=False, units=''):
    a = np.ma.masked_invalid(a)
    step = 4                                                    # 5' -> 20' for the picture
    sub = a[::step, ::step]
    if log:
        sub = np.ma.masked_less_equal(sub, 0)
        norm = matplotlib.colors.LogNorm(vmin=vmin, vmax=vmax)
        im = ax.pcolormesh(lon[::step], lat[::step], sub, cmap=cmap, norm=norm, shading='nearest', rasterized=True)
    else:
        im = ax.pcolormesh(lon[::step], lat[::step], sub, cmap=cmap, vmin=vmin, vmax=vmax, shading='nearest', rasterized=True)
    ax.set_title(title, fontsize=10)
    ax.set_aspect('equal')
    ax.set_xlim(-180, 180); ax.set_ylim(-56, 84)
    cb = plt.colorbar(im, ax=ax, fraction=0.025, pad=0.02)
    cb.set_label(units)


def main():
    args = parse_args()
    os.makedirs(args.outdir, exist_ok=True)
    dom = xr.open_dataset(args.domain)
    land = np.nan_to_num(dom['mask'].values) == 1
    lat, lon = dom['lat'].values, dom['lon'].values
    ds = xr.open_dataset(args.file)
    cs, cr, cd, mm = (ds[v].values for v in ('cpsurface', 'cprate', 'cpdistinct', 'max_moist'))

    fig, axs = plt.subplots(3, 2, figsize=(18, 16))
    draw(axs[0, 0], lat, lon, np.where(land, cr * 1000, np.nan), 'cprate (max capillary flux)', 'viridis',
         vmin=1e-3, vmax=1, log=True, units='mm/day (log)')
    draw(axs[0, 1], lat, lon, np.where(land & (cr != 0), cd, np.nan), 'cpdistinct (extinction depth) on EVT cells', 'magma',
         vmin=1, vmax=4, units='m')
    draw(axs[1, 0], lat, lon, np.where(land, cs, np.nan), 'cpsurface (EVT surface = bottom of VIC column)', 'terrain',
         vmin=-100, vmax=3000, units='m')
    for l in range(3):
        ax = axs[1, 1] if l == 0 else axs[2, l - 1]
        vmax = {0: 200, 1: 2500, 2: 150}[l]
        draw(ax, lat, lon, np.where(land, mm[l], np.nan), 'max_moist layer %d' % (l + 1), 'YlGnBu', vmin=0, vmax=vmax, units='mm')
    fig.suptitle(os.path.basename(args.file), fontsize=12)
    fig.tight_layout()
    out = os.path.join(args.outdir, args.prefix + '_fields.png')
    fig.savefig(out, dpi=110); plt.close(fig)
    print('->', out)

    if args.compare:
        o = xr.open_dataset(args.compare)
        ocs, omm = o['cpsurface'].values, o['max_moist'].values
        fig, axs = plt.subplots(2, 2, figsize=(18, 11))
        draw(axs[0, 0], lat, lon, np.where(land, cs - ocs, np.nan), 'cpsurface: new - old', 'RdBu', vmin=-5, vmax=5, units='m')
        for l in range(3):
            ax = axs.flat[l + 1]
            lim = {0: 40, 1: 2000, 2: 100}[l]
            draw(ax, lat, lon, np.where(land, mm[l] - omm[l], np.nan), 'max_moist layer %d: new - old' % (l + 1), 'RdBu',
                 vmin=-lim, vmax=lim, units='mm')
        fig.suptitle('%s  minus  %s' % (os.path.basename(args.file), os.path.basename(args.compare)), fontsize=12)
        fig.tight_layout()
        out = os.path.join(args.outdir, args.prefix + '_diff.png')
        fig.savefig(out, dpi=110); plt.close(fig)
        print('->', out)


if __name__ == '__main__':
    main()
