#!/usr/bin/env python
"""Render the hydrogeological and RIV/DRN inputs of the global MODFLOW 6 steady state.

For each source layer that reaches the aquifer -- thickness (damc_ave), the
log-permeability classes (lkmc), specific yield (StorCoeff) and the recession
coefficient (KQ3) -- a global map plus three focus windows; the sediment-basin /
mountain classification that underlies the thickness map; a figure of how the
thickness is assigned inside basins; and the RIV/DRN source layers with the
parameters derived from them. A JSON holding every number quoted in the
accompanying documentation is written alongside the figures.

Figure text is English on purpose: the compute nodes have no CJK fonts. The
Chinese narrative lives in the HTML that embeds these figures.

Nothing is hard-wired; every path comes from the command line.

Usage example:
    python plot_hydrogeology_inputs.py \
        --domain .../03vic_input/vic_global_5min_domain_nogl.nc \
        --mf-input .../07mf_input \
        --surfaces-v2 .../10mf_ss_rebuild/surfaces_v2/floodplain_surfaces_v2.nc \
        --pcr-maps .../isimip3b/inputmaps \
        --riv-drn-params .../10mf_ss_rebuild/mf_ss_gv2p41_riv_drn_params.nc \
        --hydro-means .../inputs_prod41yr_gwm_v1/mean41yr_1979_2019_natpcv_gwm_v1.nc \
        --bankfull .../inputs_prod41yr_gwm_v1/bankfull_discharge_daily_1979_2019_natpcv_gwm_v1.nc \
        --outdir docs/figures/modflow_hydrogeology
"""
import argparse
import json
import os
import traceback

import numpy as np
import xarray as xr
from scipy.stats import norm

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt                                    # noqa: E402
from matplotlib.colors import LogNorm, ListedColormap, BoundaryNorm  # noqa: E402
from matplotlib.patches import Rectangle                           # noqa: E402

RELIEF_MAX = 50.0                     # de Graaf et al. (2015) sediment-basin cut [m]
RHO, MU, G = 1000.0, 0.001, 9.81      # K = rho*g/mu * 10**logk * 86400  [m/day]
KH_MIN, KD_MIN = 0.01, 30.0           # build_npf floors
SLOPE_MIN, RIVER_WIDTH_RIV = 5.0e-5, 30.0
FOCUS = {  # lat0, lat1, lon0, lon1
    'south_asia':    (5.0, 40.0, 60.0, 100.0),     # Indus-Ganges plains against Himalaya / Tibet
    'andes':         (-45.0, 5.0, -82.0, -50.0),   # Andes, Atacama, Amazon foreland
    'north_america': (25.0, 52.0, -125.0, -75.0),  # Central Valley, Mississippi, Rockies
}
FOCUS_TITLE = {'south_asia': 'South Asia: Indus-Ganges plains vs Himalaya / Tibet',
               'andes': 'Andes / Atacama / Amazon foreland',
               'north_america': 'North America: Central Valley, Mississippi, Rockies'}
NAN_GREY = '#d9d9d9'
P = (5, 25, 50, 75, 95)


# ----------------------------------------------------------------------------- io
def pcr(path):
    """PCRaster .map -> south-up DataArray via GDAL."""
    from osgeo import gdal                                        # noqa: PLC0415
    ds = gdal.Open(path)
    if ds is None:
        raise ValueError(f'GDAL could not open {path}')
    x0, dx, _, y0, _, dy = ds.GetGeoTransform()
    b = ds.GetRasterBand(1)
    a = b.ReadAsArray().astype('float64')
    nd = b.GetNoDataValue()
    if nd is not None:
        a[np.isclose(a, nd, rtol=1e-6)] = np.nan
    lat = y0 + dy * (np.arange(ds.RasterYSize) + 0.5)
    lon = x0 + dx * (np.arange(ds.RasterXSize) + 0.5)
    da = xr.DataArray(a, dims=('lat', 'lon'), coords={'lat': lat, 'lon': lon})
    return da.isel(lat=slice(None, None, -1)) if dy < 0 else da


def onto(da, lat, lon):
    """Put any lat/lon DataArray onto the reference grid (nearest, quarter-cell tolerance)."""
    if 'latitude' in da.coords:
        da = da.rename({'latitude': 'lat', 'longitude': 'lon'})
    if float(np.diff(da.lat)[0]) < 0:
        da = da.isel(lat=slice(None, None, -1))
    da = da.squeeze(drop=True)
    return da.sel(lat=lat, lon=lon, method='nearest', tolerance=0.02).values.astype('float64')


def describe(a, m):
    v = a[m & np.isfinite(a)]
    if v.size == 0:
        return {'n': 0}
    d = {'n': int(v.size), 'nan_frac_in_mask': float(1 - v.size / m.sum()),
         'min': float(v.min()), 'max': float(v.max()), 'mean': float(v.mean())}
    d |= {f'p{p}': float(q) for p, q in zip(P, np.percentile(v, P))}
    return d


def window(lat, lon, box):
    la0, la1, lo0, lo1 = box
    ii = np.where((lat >= la0) & (lat <= la1))[0]
    jj = np.where((lon >= lo0) & (lon <= lo1))[0]
    return slice(ii[0], ii[-1] + 1), slice(jj[0], jj[-1] + 1)


# ------------------------------------------------------------------------ plotting
def show(ax, a, lat, lon, cmap, norm=None, vmin=None, vmax=None):
    ext = [float(lon.min()), float(lon.max()), float(lat.min()), float(lat.max())]
    return ax.imshow(np.ma.masked_invalid(a), origin='lower', extent=ext, cmap=cmap,
                     norm=norm, vmin=vmin, vmax=vmax, interpolation='nearest', aspect='auto')


def map_figure(out, a, lat, lon, title, cmap, cbar_label, norm=None, vmin=None, vmax=None,
               cbar_ticks=None, cbar_ticklabels=None, note=None):
    cmap = plt.get_cmap(cmap).copy() if isinstance(cmap, str) else cmap
    cmap.set_bad(NAN_GREY)
    fig = plt.figure(figsize=(15, 10.5))
    gs = fig.add_gridspec(2, 3, height_ratios=[1.35, 1], hspace=0.2, wspace=0.08)
    ax0 = fig.add_subplot(gs[0, :])
    im = show(ax0, a, lat, lon, cmap, norm, vmin, vmax)
    ax0.set_title(f'{title} -- global (grey = undefined)', fontsize=13)
    for key, box in FOCUS.items():
        la0, la1, lo0, lo1 = box
        ax0.add_patch(Rectangle((lo0, la0), lo1 - lo0, la1 - la0, fill=False,
                                edgecolor='k', linewidth=1.2))
    for k, (key, box) in enumerate(FOCUS.items()):
        ax = fig.add_subplot(gs[1, k])
        si, sj = window(lat, lon, box)
        show(ax, a[si, sj], lat[si], lon[sj], cmap, norm, vmin, vmax)
        ax.set_title(FOCUS_TITLE[key], fontsize=10)
    cb = fig.colorbar(im, ax=fig.axes, shrink=0.55, pad=0.015, label=cbar_label)
    if cbar_ticks is not None:
        cb.set_ticks(cbar_ticks)
        cb.set_ticklabels(cbar_ticklabels)
    if note:
        fig.text(0.01, 0.005, note, fontsize=9, color='#444')
    fig.savefig(out, dpi=105, bbox_inches='tight')
    plt.close(fig)
    print('wrote', out, flush=True)


def panel_grid(out, panels, lat, lon, suptitle, ncols=3, box=None):
    """panels: list of dicts(a, title, cmap, norm/vmin/vmax, cbar)."""
    n = len(panels)
    nrows = int(np.ceil(n / ncols))
    fig, axes = plt.subplots(nrows, ncols, figsize=(6.2 * ncols, 3.4 * nrows + 0.6),
                             squeeze=False)
    si, sj = (window(lat, lon, box) if box else (slice(None), slice(None)))
    for ax, p in zip(axes.ravel(), panels):
        cmap = plt.get_cmap(p['cmap']).copy() if isinstance(p['cmap'], str) else p['cmap']
        cmap.set_bad(NAN_GREY)
        im = show(ax, p['a'][si, sj], lat[si], lon[sj], cmap, p.get('norm'),
                  p.get('vmin'), p.get('vmax'))
        ax.set_title(p['title'], fontsize=10)
        cb = fig.colorbar(im, ax=ax, shrink=0.85, pad=0.02)
        cb.set_label(p.get('cbar', ''), fontsize=9)
        if 'ticks' in p:
            cb.set_ticks(p['ticks'])
            cb.set_ticklabels(p['ticklabels'])
    for ax in axes.ravel()[n:]:
        ax.axis('off')
    fig.suptitle(suptitle, fontsize=13)
    fig.tight_layout()
    fig.savefig(out, dpi=105, bbox_inches='tight')
    plt.close(fig)
    print('wrote', out, flush=True)


# ------------------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--domain', required=True)
    ap.add_argument('--mf-input', required=True)
    ap.add_argument('--surfaces-v2', required=True)
    ap.add_argument('--pcr-maps', required=True,
                    help='directory with dem_avg_05min.map and dem_floodplain_05min.map')
    ap.add_argument('--riv-drn-params', required=True)
    ap.add_argument('--hydro-means', required=True,
                    help='OUT_GWRECHARGE / OUT_DISCHARGE long-term means')
    ap.add_argument('--bankfull', required=True)
    ap.add_argument('--conf-map', default=None,
                    help='optional PCRaster boolean conflayers4.map: where a confining '
                         'layer is assumed (kl1B/kl2B are defined exactly there)')
    ap.add_argument('--conf-thick-map', default=None,
                    help='optional PCRaster thick_confLayers.map, to report its ratio to damc_ave')
    ap.add_argument('--outdir', required=True)
    args = ap.parse_args()
    os.makedirs(args.outdir, exist_ok=True)
    O = lambda name: os.path.join(args.outdir, name)  # noqa: E731

    dom = xr.open_dataset(args.domain)
    lat, lon = dom['lat'].values, dom['lon'].values
    act = np.nan_to_num(dom['mask'].values, nan=0) == 1
    area = onto(dom['area'], lat, lon)
    MF = args.mf_input
    g = lambda f, v='Band1': onto(xr.open_dataset(f'{MF}/{f}')[v], lat, lon)  # noqa: E731
    aq = g('aqdepth_ini_oc.nc')
    lk = g('ksat_log_oc.nc')
    kl1 = g('ksat_l1_conf_log_oc.nc')
    kl2 = g('ksat_l2_conf_log_oc.nc')
    sy = g('spe_yi_inp_oc.nc')
    kq3 = g('KQ3_oc.nc')
    slope = g('riv_slope_oc.nc')
    dem = g('dem_ini_oc.nc', 'elev')
    sv2 = xr.open_dataset(args.surfaces_v2)
    z0 = np.minimum(onto(sv2['z0_floodplain'], lat, lon), dem)      # terrain clamp as in the model
    mind = np.minimum(onto(sv2['min_dem'], lat, lon), dem)
    hm = xr.open_dataset(args.hydro_means)
    qmean = onto(hm['OUT_DISCHARGE'], lat, lon)
    qbank = onto(xr.open_dataset(args.bankfull)['bankfull_discharge'], lat, lon)
    rp = xr.open_dataset(args.riv_drn_params)
    R = {k: onto(rp[k], lat, lon) for k in rp.data_vars}
    # de Graaf's own DEM pair, for the basin/mountain criterion
    relief = onto(pcr(f'{args.pcr_maps}/dem_avg_05min.map'), lat, lon) \
        - onto(pcr(f'{args.pcr_maps}/dem_floodplain_05min.map'), lat, lon)

    stats = {'domain_cells': int(act.sum()), 'focus_windows': FOCUS}
    land = lambda a: np.where(act, a, np.nan)  # noqa: E731
    have, gap = act & np.isfinite(aq), act & ~np.isfinite(aq)

    # ---- 1. aquifer thickness ------------------------------------------------
    try:
        map_figure(O('map_aqdepth_damc_ave.png'), land(aq), lat, lon,
                   'damc_ave -- aquifer thickness D [m] (de Graaf et al. 2015)',
                   'viridis', 'D [m], log scale', norm=LogNorm(16, 5000),
                   note=f'undefined on {gap.sum():,} of {act.sum():,} active cells '
                        f'({gap.sum() / act.sum():.1%}); the script falls back to 200 m there')
        stats['aqdepth'] = describe(aq, act) | {'n_gap': int(gap.sum()),
                                                 'gap_frac': float(gap.sum() / act.sum()),
                                                 'n_unique': int(np.unique(aq[have]).size)}
    except Exception:
        traceback.print_exc()

    # ---- 2. basin / mountain classification ------------------------------------
    try:
        basin = act & np.isfinite(relief) & (relief <= RELIEF_MAX)
        mtn = act & np.isfinite(relief) & (relief > RELIEF_MAX)
        cls = np.full(aq.shape, np.nan)
        cls[basin & have] = 0
        cls[basin & gap] = 1
        cls[mtn & have] = 2
        cls[mtn & gap] = 3
        counts = [int((cls == k).sum()) for k in range(4)]
        cmap = ListedColormap(['#185FA5', '#9ecae1', '#fdae6b', '#d94801'])
        labels = [f'basin (relief<=50 m) & D defined  {counts[0]:,}',
                  f'basin & D missing  {counts[1]:,}',
                  f'mountain (relief>50 m) & D defined  {counts[2]:,}',
                  f'mountain & D missing  {counts[3]:,}']
        map_figure(O('map_basin_mountain_classes.png'), cls, lat, lon,
                   'Sediment basin vs mountain range: de Graaf relief criterion vs where damc_ave has a value',
                   cmap, '', norm=BoundaryNorm(np.arange(-0.5, 4.5, 1), 4),
                   cbar_ticks=[0, 1, 2, 3], cbar_ticklabels=labels,
                   note='relief = dem_avg_05min - dem_floodplain_05min (de Graaf\'s own PCRaster maps); '
                        f'agreement {(counts[0] + counts[3]) / sum(counts):.1%}')
        stats['classification'] = {'basin_defined': counts[0], 'basin_gap': counts[1],
                                   'mountain_defined': counts[2], 'mountain_gap': counts[3],
                                   'relief_median_defined': float(np.nanmedian(relief[have])),
                                   'relief_median_gap': float(np.nanmedian(relief[gap]))}
    except Exception:
        traceback.print_exc()

    # ---- 3. log-permeability classes -----------------------------------------
    try:
        vals = np.unique(lk[act & np.isfinite(lk)])
        K = RHO * (10.0 ** vals) * (G / MU) * 86400.0
        idx = np.full(lk.shape, np.nan)
        for i, v in enumerate(vals):
            idx[np.isclose(lk, v)] = i
        cmap = ListedColormap(plt.get_cmap('tab10').colors[:len(vals)])
        labels = [f'logk {v:.2f}  K {k:.3g} m/d  ({int(np.sum(idx[act] == i)):,} cells)'
                  for i, (v, k) in enumerate(zip(vals, K))]
        map_figure(O('map_ksat_log_lkmc.png'), land(idx), lat, lon,
                   'lkmc_ave -- bulk log10 permeability class (GLiM lithology x Gleeson et al. 2011)',
                   cmap, '', norm=BoundaryNorm(np.arange(-0.5, len(vals) + 0.5, 1), len(vals)),
                   cbar_ticks=list(range(len(vals))), cbar_ticklabels=labels,
                   note=f'K = rho*g/mu * 10^logk * 86400; classes below {KH_MIN} m/d are raised to it; '
                        f'kl1B/kl2B override where defined ({np.isfinite(kl1[act]).mean():.1%} of cells)')
        stats['ksat_log'] = describe(lk, act) | {
            'classes_logk': [float(v) for v in vals], 'classes_K_mday': [float(k) for k in K],
            'class_counts': [int(np.sum(idx[act] == i)) for i in range(len(vals))],
            'kl1_defined_frac': float(np.isfinite(kl1[act]).mean()),
            'kl2_defined_frac': float(np.isfinite(kl2[act]).mean()),
            'kl1_unique': [float(v) for v in np.unique(kl1[act & np.isfinite(kl1)])],
            'kl2_unique': [float(v) for v in np.unique(kl2[act & np.isfinite(kl2)])]}
    except Exception:
        traceback.print_exc()

    # ---- 3b. confining layers (kl1B / kl2B mask) ------------------------------
    if args.conf_map:
        try:
            cf = onto(pcr(args.conf_map), lat, lon)
            cls = np.full(cf.shape, np.nan)
            cls[act & (cf == 0)] = 0
            cls[act & (cf == 1)] = 1
            n0, n1 = int((cls == 0).sum()), int((cls == 1).sum())
            nn = int((act & ~np.isfinite(cf)).sum())
            K1 = RHO * (10.0 ** np.nanmedian(kl1[act])) * (G / MU) * 86400.0
            K2 = RHO * (10.0 ** np.nanmedian(kl2[act])) * (G / MU) * 86400.0
            cmap = ListedColormap(['#e8e4dc', '#185FA5'])
            map_figure(O('map_confining_layers.png'), cls, lat, lon,
                       'conflayers4 -- where a confining layer is assumed (de Graaf et al. 2017); '
                       'kl1B / kl2B are defined exactly there',
                       cmap, '', norm=BoundaryNorm([-0.5, 0.5, 1.5], 2), cbar_ticks=[0, 1],
                       cbar_ticklabels=[f'mapped, no confining layer  {n0:,}',
                                        f'confining layer present  {n1:,}'],
                       note=f'grey = not mapped ({nn:,} cells). Where present: top layer K <- kl2B = '
                            f'10^{np.nanmedian(kl2[act]):.2f} m2 ({K2:.3f} m/d), bottom layer K <- kl1B = '
                            f'10^{np.nanmedian(kl1[act]):.2f} m2 ({K1:.1f} m/d)')
            e = {'n_present': n1, 'n_mapped_absent': n0, 'n_not_mapped': nn,
                 'kl1_defined_exactly_where_present': bool(np.array_equal(np.isfinite(kl1) & act, cls == 1)),
                 'kl1_logk': float(np.nanmedian(kl1[act])), 'kl1_K_mday': float(K1),
                 'kl2_logk': float(np.nanmedian(kl2[act])), 'kl2_K_mday': float(K2),
                 'lkmc_classes_under_confining': {f'{v:.2f}': int(np.sum(np.isclose(lk[cls == 1], v)))
                                                  for v in np.unique(lk[act & np.isfinite(lk)])},
                 'damc_p50_under_confining': float(np.nanmedian(aq[cls == 1])),
                 'damc_missing_under_confining': int(np.sum((cls == 1) & ~np.isfinite(aq)))}
            if args.conf_thick_map:
                th = onto(pcr(args.conf_thick_map), lat, lon)
                b = act & np.isfinite(th) & np.isfinite(aq)
                r = th[b] / aq[b]
                e['thick_confLayers'] = {'n_defined': int((act & np.isfinite(th)).sum()),
                                         'n_also_confining': int(np.sum((cls == 1) & np.isfinite(th))),
                                         'ratio_to_damc_min': float(r.min()), 'ratio_to_damc_max': float(r.max()),
                                         'ratio_to_damc_p50': float(np.median(r)),
                                         'thick_p50_m': float(np.median(th[act & np.isfinite(th)]))}
            stats['confining'] = e
        except Exception:
            traceback.print_exc()

    # ---- 4. specific yield ----------------------------------------------------
    try:
        map_figure(O('map_sy_storcoeff.png'), land(sy), lat, lon,
                   'StorCoeff_NEW -- specific yield Sy [-]', 'YlGnBu', 'Sy [-] (colour clipped at 0.4)',
                   vmin=0, vmax=0.4,
                   note=f'{int(np.sum(sy[act] > 1)):,} cells > 1 (max {np.nanmax(sy[act]):.2f}) are clipped to 1; '
                        'floor 0.11 applied everywhere; only enters the DRN conductance (no STO package)')
        stats['sy'] = describe(sy, act) | {'n_gt_1': int(np.sum(sy[act] > 1)),
                                           'n_unique': int(np.unique(sy[act & np.isfinite(sy)]).size)}
    except Exception:
        traceback.print_exc()

    # ---- 5. recession coefficient --------------------------------------------
    try:
        map_figure(O('map_kq3_recess.png'), land(kq3), lat, lon,
                   'Recess_NEW -- PCR-GLOBWB recession coefficient J [1/day]', 'magma',
                   'J [1/day], log scale', norm=LogNorm(1e-4, 1),
                   note='clipped to [1e-4, 1] in build_drn; DRN conductance = J * Sy * A')
        stats['kq3'] = describe(kq3, act) | {'n_unique': int(np.unique(kq3[act & np.isfinite(kq3)]).size)}
    except Exception:
        traceback.print_exc()

    # ---- 6. thickness-assignment mechanism -------------------------------------
    try:
        band = have & np.isfinite(relief) & (relief > 0) & (relief < RELIEF_MAX)
        F = relief[band]
        D = aq[band]
        Z = norm.ppf(np.clip(1.0 - F / RELIEF_MAX, 1e-12, 1 - 1e-12))
        A = np.vstack([np.ones_like(Z), Z]).T
        coef, *_ = np.linalg.lstsq(A, np.log(D), rcond=None)
        fig, axes = plt.subplots(2, 2, figsize=(13, 9.5))
        ax = axes[0, 0]
        hb = ax.hexbin(F, D, yscale='log', gridsize=70, bins='log', cmap='Blues', mincnt=1)
        edges = np.arange(0, RELIEF_MAX + 2.5, 2.5)
        mids, meds = [], []
        for lo, hi in zip(edges[:-1], edges[1:]):
            m = (F >= lo) & (F < hi)
            if m.sum() > 50:
                mids.append((lo + hi) / 2)
                meds.append(np.median(D[m]))
        ax.plot(mids, meds, 'r-', lw=2, label='median D per 2.5 m relief bin')
        ax.set_xlabel('relief = surface - floodplain elevation [m]')
        ax.set_ylabel('D = damc_ave [m]')
        ax.set_title('Inside the basin cut: thinner as relief grows')
        ax.legend(loc='upper right')
        fig.colorbar(hb, ax=ax, label='cells (log)')
        ax = axes[0, 1]
        hb = ax.hexbin(Z, np.log(D), gridsize=70, bins='log', cmap='Blues', mincnt=1)
        zz = np.linspace(-3, 3, 50)
        ax.plot(zz, coef[0] + coef[1] * zz, 'r-', lw=2,
                label=f'fit: lnD = {coef[0]:.2f} + {coef[1]:.3f} Z  ->  mean D {np.exp(coef[0]):.0f} m, '
                      f'CV {coef[1] / coef[0]:.3f}')
        ax.set_xlabel('Z = Phi^-1(1 - relief/50)')
        ax.set_ylabel('ln D')
        ax.set_title('The published estimator: ln D linear in the normal ordinate Z')
        ax.legend(loc='lower right', fontsize=9)
        fig.colorbar(hb, ax=ax, label='cells (log)')
        ax = axes[1, 0]
        ax.hist(np.log(aq[have]), bins=120, color='#378ADD')
        for v, t in [(50, 'lnD prior 50 m'), (500, 'lnD prior 500 m')]:
            ax.axvline(np.log(v), color='r', ls='--')
            ax.text(np.log(v), ax.get_ylim()[1] * 0.9, t, rotation=90, va='top', ha='right', fontsize=9)
        ax.set_xlabel('ln D (all cells with a value)')
        ax.set_ylabel('cells')
        ax.set_title('D is log-normal; the prior for its mean is U(50, 500) m')
        ax = axes[1, 1]
        bins = [0, 10, 20, 30, 40, 50, 60, 75, 100, 150, 300, 1e9]
        fr, lbl = [], []
        for lo, hi in zip(bins[:-1], bins[1:]):
            m = act & np.isfinite(relief) & (relief >= lo) & (relief < hi)
            fr.append(np.isfinite(aq[m]).mean() if m.sum() else np.nan)
            lbl.append(f'{lo:g}-{hi:g}' if hi < 1e8 else f'>{lo:g}')
        ax.bar(range(len(fr)), fr, color=['#185FA5' if b < 50 else '#d94801' for b in bins[:-1]])
        ax.set_xticks(range(len(fr)))
        ax.set_xticklabels(lbl, rotation=45, fontsize=9)
        ax.axvline(4.5, color='k', ls=':')
        ax.set_xlabel('relief bin [m]')
        ax.set_ylabel('fraction of cells with a D value')
        ax.set_title('Beyond the 50 m cut the map is (mostly) undefined')
        fig.suptitle('How damc_ave assigns thickness (de Graaf et al. 2015, section 2.2), reconstructed on the VIC grid',
                     fontsize=13)
        fig.tight_layout()
        fig.savefig(O('thickness_mechanism.png'), dpi=105, bbox_inches='tight')
        plt.close(fig)
        stats['mechanism'] = {'fit_lnD_intercept': float(coef[0]), 'fit_slope': float(coef[1]),
                              'implied_mean_D_m': float(np.exp(coef[0])),
                              'implied_CV': float(coef[1] / coef[0]), 'n_fit': int(band.sum()),
                              'defined_fraction_by_relief_bin': dict(zip(lbl, [float(x) for x in fr]))}
        print('wrote', O('thickness_mechanism.png'), flush=True)
    except Exception:
        traceback.print_exc()

    # ---- 7. RIV / DRN sources and derived --------------------------------------
    try:
        width = R['riv_width']
        isr = R['riv_is_river'] == 1
        depth_avg = R['riv_stage'] - R['riv_bed']
        sources = [
            dict(a=land(qbank), title='Qbank: 1.5-yr return-period daily discharge [m3/s]', cmap='Blues',
                 norm=LogNorm(0.1, 1e5), cbar='m3/s'),
            dict(a=land(qmean), title='Qmean: 41-yr mean discharge [m3/s]', cmap='Blues',
                 norm=LogNorm(0.1, 1e5), cbar='m3/s'),
            dict(a=land(slope), title='riv_slope: channel gradient S [-] (PCR gradient_05min)', cmap='magma',
                 norm=LogNorm(1e-5, 1e-1), cbar='-'),
            dict(a=land(dem - z0), title='dem - z0_floodplain: floodplain below cell mean [m]', cmap='viridis',
                 norm=LogNorm(1, 1000), cbar='m'),
            dict(a=land(dem - mind), title='dem - min_dem: lowest pixel below cell mean [m]', cmap='viridis',
                 norm=LogNorm(1, 1000), cbar='m'),
            dict(a=land(np.where(isr, 1.0, 0.0)), title='riv_is_river: width >= 30 m & valid slope & Qbank > 0',
                 cmap=ListedColormap(['#F1F0EE', '#185FA5']), norm=BoundaryNorm([-0.5, 0.5, 1.5], 2),
                 cbar='', ticks=[0, 1], ticklabels=['drain-style', 'true river']),
        ]
        panel_grid(O('riv_sources_global.png'), sources, lat, lon,
                   'RIV / DRN source layers (active domain; grey = missing)')
        derived = [
            dict(a=land(width), title='width = max(4.8*sqrt(Qbank), 0.5) [m]', cmap='Blues',
                 norm=LogNorm(0.5, 3000), cbar='m'),
            dict(a=land(R['riv_depth_bkfl']), title='bankfull depth ((n*sqrt(Qbank))/(4.8*sqrt(S)))^0.6 [m]',
                 cmap='viridis', vmin=0, vmax=15, cbar='m'),
            dict(a=land(depth_avg), title='stage - bed = ((n*Qmean)/(w*sqrt(S)))^0.6 [m] (0 on drain-style)',
                 cmap='viridis', vmin=0, vmax=8, cbar='m'),
            dict(a=land(R['riv_cond']), title='RIV conductance [m2/day]', cmap='magma',
                 norm=LogNorm(1e3, 1e8), cbar='m2/day'),
            dict(a=land(R['drn_cond']), title='DRN conductance = J*Sy*A [m2/day]', cmap='magma',
                 norm=LogNorm(1e2, 1e7), cbar='m2/day'),
            dict(a=land(dem - R['riv_stage']), title='dem - RIV stage: river level below cell mean [m]',
                 cmap='viridis', norm=LogNorm(1, 1000), cbar='m'),
        ]
        panel_grid(O('riv_derived_global.png'), derived, lat, lon,
                   'RIV / DRN parameters as built for the production run (gv2p41)')
        panel_grid(O('riv_derived_south_asia.png'), derived, lat, lon,
                   'RIV / DRN parameters, South Asia window', box=FOCUS['south_asia'])
        panel_grid(O('riv_sources_south_asia.png'), sources, lat, lon,
                   'RIV / DRN source layers, South Asia window', box=FOCUS['south_asia'])
        stats['riv'] = {
            'qbank': describe(qbank, act) | {'n_zero': int(np.sum(qbank[act] == 0))},
            'qmean': describe(qmean, act),
            'slope': describe(slope, act) | {'n_below_floor_true_rivers':
                                             int(np.sum(act & np.isfinite(slope) & (slope < SLOPE_MIN) & (width >= RIVER_WIDTH_RIV)))},
            'dem_minus_z0': describe(dem - z0, act),
            'dem_minus_min_dem': describe(dem - mind, act),
            'width': describe(width, act),
            'width_true_rivers': describe(width, act & isr),
            'depth_bkfl_true_rivers': describe(R['riv_depth_bkfl'], act & isr),
            'depth_avg_true_rivers': describe(depth_avg, act & isr),
            'riv_cond_true_rivers': describe(R['riv_cond'], act & isr),
            'riv_cond_drain_style': describe(R['riv_cond'], act & ~isr),
            'drn_cond': describe(R['drn_cond'], act),
            'dem_minus_stage': describe(dem - R['riv_stage'], act),
            'n_true_river': int((act & isr).sum()), 'n_drain_style': int((act & ~isr).sum()),
            'n_drn': int(np.sum(act & np.isfinite(R['drn_cond']))),
        }
    except Exception:
        traceback.print_exc()

    with open(O('hydrogeology_inputs_stats.json'), 'w') as fh:
        json.dump(stats, fh, indent=1)
    print('wrote', O('hydrogeology_inputs_stats.json'))


if __name__ == '__main__':
    main()
