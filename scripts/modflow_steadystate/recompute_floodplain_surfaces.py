#!/usr/bin/env python
"""Recompute min_dem and Z0_floodplain from the HydroSHEDS 30-arcsec DEM.

Motivation (audit 2026-08-23): the legacy `dem_min_05min` / `dem_floodplain_05min`
surfaces stem from the PCR-GLOBWB DEM, which disagrees with the VIC DEM
(HydroSHEDS-based `elevation_params_5min_global.nc`) by up to ~2400 m in steep
terrain. Drain elevations pinned above the land surface produced the spurious
extreme artesian heads of the legacy MODFLOW runs. Recomputing both surfaces
from the SAME DEM that underlies the VIC elevation parameters makes
min_dem <= Z0_floodplain <= dem_mean self-consistent by construction.

Method
------
The 30-arcsec DEM divides each 5-arcmin cell into exactly 10 x 10 sub-pixels.
Per cell:
  * min_dem_v2      = minimum of the valid sub-pixels
  * Z0_floodplain_v2 = P-th percentile of the valid sub-pixels

The percentile P is CALIBRATED EMPIRICALLY against the legacy product: in
low-relief cells (sub-cell relief < --flat-relief, default 50 m) the PCR and
HydroSHEDS DEMs agree, so the legacy Z0 values there encode the (undocumented)
original PCR definition. P is chosen from 1..30 to minimise the mean absolute
deviation from the legacy Z0 over those cells, which keeps lowland behaviour
continuous with the historical runs while fixing the mountains.

Output: min_dem / z0_floodplain NetCDFs on the VIC 5-arcmin grid
(lat ascending, -56..84) plus a calibration report JSON.
"""

import argparse
import json
import os
import sys
from datetime import datetime, timezone

import numpy as np
import xarray as xr
from osgeo import gdal

DEM_30S = ('/lustre/nobackup/WUR/ESG/liu297/vic_global/00pre_analysis/'
           'downscaling5min/05Elevation/input/hyd_glo_dem_30s.tif')
LEGACY_Z0 = ('/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/'
             '07mf_input/Z0_floodplain_oc.nc')
LEGACY_MIN = ('/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/'
              '07mf_input/min_dem_oc.nc')
VIC_DEM = ('/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/'
           '07mf_input/dem_ini_oc.nc')

BLOCK = 10                      # 30-arcsec pixels per 5-arcmin cell edge
PCT_CANDIDATES = list(range(1, 31))


def parse_args():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out-dir', required=True)
    p.add_argument('--flat-relief', type=float, default=50.0,
                   help='Sub-cell relief threshold [m] defining the flat-cell '
                        'calibration subset')
    p.add_argument('--percentile', type=float, default=None,
                   help='Skip calibration and use this percentile directly')
    return p.parse_args()


def load_blocks():
    """Return the 30s DEM as (nrow5, ncol5, 100) with NaN for nodata."""
    ds = gdal.Open(DEM_30S)
    band = ds.GetRasterBand(1)
    nodata = band.GetNoDataValue()
    arr = band.ReadAsArray().astype(np.float32)          # (16800, 43200), north-up
    if nodata is not None:
        arr[arr == nodata] = np.nan
    arr = np.flipud(arr)                                 # -> lat ascending
    ny, nx = arr.shape
    nrow5, ncol5 = ny // BLOCK, nx // BLOCK
    blocks = (arr.reshape(nrow5, BLOCK, ncol5, BLOCK)
                 .transpose(0, 2, 1, 3)
                 .reshape(nrow5, ncol5, BLOCK * BLOCK))
    return blocks


def block_reduce(blocks):
    """Per-cell min, max, mean, count and percentile candidates."""
    count = np.sum(~np.isnan(blocks), axis=2)
    full = count == BLOCK * BLOCK
    dmin = np.full(count.shape, np.nan, np.float32)
    dmax = np.full(count.shape, np.nan, np.float32)
    dmean = np.full(count.shape, np.nan, np.float32)
    # fast path: fully valid cells
    fb = blocks[full]
    dmin[full] = fb.min(axis=1)
    dmax[full] = fb.max(axis=1)
    dmean[full] = fb.mean(axis=1)
    pct = np.full((len(PCT_CANDIDATES),) + count.shape, np.nan, np.float32)
    pct[:, full] = np.percentile(fb, PCT_CANDIDATES, axis=1).astype(np.float32)
    # slow path: coastal cells with partial coverage
    part = (count > 0) & ~full
    if part.any():
        pb = blocks[part]
        dmin[part] = np.nanmin(pb, axis=1)
        dmax[part] = np.nanmax(pb, axis=1)
        dmean[part] = np.nanmean(pb, axis=1)
        pct[:, part] = np.nanpercentile(pb, PCT_CANDIDATES, axis=1).astype(np.float32)
    print(f'cells: full={int(full.sum()):,} partial={int(part.sum()):,} '
          f'empty={int((count == 0).sum()):,}', flush=True)
    return dmin, dmax, dmean, pct


def main():
    args = parse_args()
    os.makedirs(args.out_dir, exist_ok=True)

    print('loading 30s DEM ...', flush=True)
    blocks = load_blocks()
    print('reducing blocks ...', flush=True)
    dmin, dmax, dmean, pct = block_reduce(blocks)
    del blocks

    legacy_z0 = xr.open_dataset(LEGACY_Z0)['Band1']
    lat, lon = legacy_z0['lat'].values, legacy_z0['lon'].values
    z0_old = legacy_z0.values
    vic_dem = xr.open_dataset(VIC_DEM)['elev'].values
    if dmin.shape != z0_old.shape:
        sys.exit(f'ERROR: reduced grid {dmin.shape} != legacy grid {z0_old.shape}')

    # cross-check: block mean vs the VIC dem (same source DEM expected)
    both = ~np.isnan(dmean) & ~np.isnan(vic_dem)
    dem_bias = float(np.nanmedian((dmean - vic_dem)[both]))
    dem_mae = float(np.nanmean(np.abs((dmean - vic_dem)[both])))
    print(f'block-mean vs VIC dem: median bias {dem_bias:.2f} m, MAE {dem_mae:.2f} m',
          flush=True)

    # ---- empirical percentile calibration on flat cells ----
    relief = dmax - dmin
    flat = (relief < args.flat_relief) & ~np.isnan(z0_old) & ~np.isnan(dmin)
    n_flat = int(flat.sum())
    scores = {}
    for k, p in enumerate(PCT_CANDIDATES):
        d = pct[k][flat] - z0_old[flat]
        scores[p] = {'mae': float(np.mean(np.abs(d))),
                     'median_bias': float(np.median(d))}
    if args.percentile is not None:
        best_p = int(args.percentile)
        if best_p not in PCT_CANDIDATES:
            sys.exit(f'ERROR: --percentile must be one of {PCT_CANDIDATES}')
    else:
        best_p = min(scores, key=lambda p: scores[p]['mae'])
    print(f'calibration on {n_flat:,} flat cells (relief < {args.flat_relief} m): '
          f'chosen percentile P{best_p} '
          f'(MAE {scores[best_p]["mae"]:.2f} m, '
          f'bias {scores[best_p]["median_bias"]:.2f} m)', flush=True)

    z0_new = pct[PCT_CANDIDATES.index(best_p)]

    # consistency by construction; enforce ordering against float noise
    z0_new = np.fmax(z0_new, dmin)

    created = datetime.now(timezone.utc).isoformat()
    common = {'source_dem': DEM_30S,
              'created': created,
              'created_by': os.path.basename(__file__)}
    ds_out = xr.Dataset(
        {'min_dem': (('lat', 'lon'), dmin),
         'z0_floodplain': (('lat', 'lon'), z0_new.astype(np.float32)),
         'subcell_relief': (('lat', 'lon'), relief.astype(np.float32)),
         'dem_mean_30s': (('lat', 'lon'), dmean)},
        coords={'lat': lat, 'lon': lon})
    ds_out['min_dem'].attrs = {'units': 'm', 'long_name':
                               'minimum 30-arcsec elevation within the 5-arcmin cell'} | common
    ds_out['z0_floodplain'].attrs = {'units': 'm', 'long_name':
                                     f'P{best_p} of 30-arcsec elevations within the cell '
                                     '(floodplain surface)',
                                     'percentile': float(best_p),
                                     'calibration': f'MAE-optimal match to legacy Z0 on '
                                                    f'{n_flat} cells with relief < '
                                                    f'{args.flat_relief} m'} | common
    out_nc = os.path.join(args.out_dir, 'floodplain_surfaces_v2.nc')
    enc = {v: {'zlib': True, 'complevel': 4} for v in ds_out.data_vars}
    ds_out.to_netcdf(out_nc, encoding=enc)

    # legacy-vs-new diagnostics
    min_old = xr.open_dataset(LEGACY_MIN)['Band1'].values
    report = {
        'created_utc': created,
        'source_dem': DEM_30S,
        'best_percentile': float(best_p),
        'n_flat_calibration_cells': n_flat,
        'flat_relief_threshold_m': args.flat_relief,
        'percentile_scores': scores,
        'dem_mean_vs_vic_dem': {'median_bias_m': dem_bias, 'mae_m': dem_mae},
        'z0_new_minus_legacy_m': {
            'median': float(np.nanmedian(z0_new - z0_old)),
            'p05': float(np.nanpercentile(z0_new - z0_old, 5)),
            'p95': float(np.nanpercentile(z0_new - z0_old, 95))},
        'min_new_minus_legacy_m': {
            'median': float(np.nanmedian(dmin - min_old)),
            'p05': float(np.nanpercentile(dmin - min_old, 5)),
            'p95': float(np.nanpercentile(dmin - min_old, 95))},
        'n_z0_above_vic_dem_10m_legacy': int(np.nansum(z0_old > vic_dem + 10)),
        'n_z0_above_vic_dem_10m_new': int(np.nansum(z0_new > vic_dem + 10)),
    }
    with open(os.path.join(args.out_dir, 'floodplain_surfaces_v2.calibration.json'),
              'w') as f:
        json.dump(report, f, indent=2)
    print(json.dumps({k: report[k] for k in report if k != 'percentile_scores'},
                     indent=2), flush=True)
    print(f'surfaces written to {out_nc}', flush=True)


if __name__ == '__main__':
    main()
