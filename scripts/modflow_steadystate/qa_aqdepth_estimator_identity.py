"""Is thickness_05min the same de Graaf estimator, applied outside its mask?

de Graaf et al. (2015) build the thickness from relief F = surface - floodplain:
    F'(x) = 1 - (F - Fmin)/(Fmax - Fmin),  Fmin=0, Fmax=50 m
    Z(x)  = Phi^-1(F'(x))
    ln D  = lnDbar * (1 + CV * Z)
so ln(thickness) must be LINEAR in Z. If thickness_05min fits the same line as
damc_ave, it is the same estimator -- and its values in the mountains are that
formula extrapolated past the 50 m relief cut, not independent information.
"""
import argparse
import json

import numpy as np
import xarray as xr
from scipy.stats import norm
from osgeo import gdal

RELIEF_MAX = 50.0   # de Graaf et al. (2015): Fmax, the sediment-basin cut [m]
RELIEF_BANDS = [(50, 75), (75, 100), (100, 200), (200, 500), (500, 1e9)]

def pcr(p):
    """Read a PCRaster .map (or any GDAL raster) as a south-up DataArray."""
    ds = gdal.Open(p); b = ds.GetRasterBand(1)
    a = b.ReadAsArray().astype('float64'); nd = b.GetNoDataValue()
    if nd is not None: a[np.isclose(a, nd, rtol=1e-6)] = np.nan
    x0, dx, _, y0, _, dy = ds.GetGeoTransform()
    return xr.DataArray(a, dims=('lat','lon'),
        coords={'lat': y0+dy*(np.arange(ds.RasterYSize)+.5),
                'lon': x0+dx*(np.arange(ds.RasterXSize)+.5)}).isel(lat=slice(None,None,-1))

ap = argparse.ArgumentParser(description=__doc__,
                             formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--domain', required=True)
ap.add_argument('--domain-var', default='mask')
ap.add_argument('--masked', required=True,
                help='the masked thickness map (damc_ave / aqdepth_ini_oc)')
ap.add_argument('--masked-var', default='Band1')
ap.add_argument('--unmasked', required=True,
                help='the candidate map to test (thickness_05min)')
ap.add_argument('--unmasked-var', default='thickness_05min_map')
ap.add_argument('--surface', required=True, help='land-surface elevation raster')
ap.add_argument('--floodplain', required=True, help='floodplain elevation raster')
ap.add_argument('--out', required=True, help='JSON to write')
args = ap.parse_args()

dom = xr.open_dataset(args.domain)[args.domain_var]
active = np.nan_to_num(dom.values, nan=0) == 1
sel = dict(lat=dom.lat, lon=dom.lon)
S = lambda da: da.sel(**sel, method='nearest', tolerance=0.02).values

aq = xr.open_dataset(args.masked)[args.masked_var].values.astype('float64')
t = xr.open_dataset(args.unmasked)[args.unmasked_var]
if np.diff(t.lat)[0] < 0: t = t.isel(lat=slice(None,None,-1))
tv = S(t).astype('float64')
F = S(pcr(args.surface)) - S(pcr(args.floodplain))

out = {}
# Z from the published transform, valid only for 0 < F < 50
Fp = 1.0 - F/RELIEF_MAX
with np.errstate(all='ignore'):
    Z = norm.ppf(np.clip(Fp, 1e-12, 1-1e-12))
Z[~np.isfinite(F)] = np.nan

def fit(name, D, m):
    m = m & np.isfinite(D) & np.isfinite(Z) & (D > 0)
    if m.sum() < 1000: return {'name': name, 'n': int(m.sum())}
    y, x = np.log(D[m]), Z[m]
    A = np.vstack([np.ones_like(x), x]).T
    coef, *_ = np.linalg.lstsq(A, y, rcond=None)
    pred = A @ coef
    r2 = 1 - ((y-pred)**2).sum()/((y-y.mean())**2).sum()
    return {'name': name, 'n': int(m.sum()), 'intercept_lnDbar': float(coef[0]),
            'slope': float(coef[1]), 'implied_Dbar_m': float(np.exp(coef[0])),
            'implied_CV': float(coef[1]/coef[0]), 'r2': float(r2)}

band = active & (F > 0) & (F < RELIEF_MAX)   # strictly inside the published range
out['fit_masked']   = fit(args.masked, aq, band)
out['fit_unmasked'] = fit(args.unmasked, tv, band)
out['band_cells'] = int(band.sum())

# behaviour beyond the 50 m cut, where the published method declares no aquifer
for lo, hi in RELIEF_BANDS:
    m = active & (F >= lo) & (F < hi) & np.isfinite(tv)
    if m.sum() == 0: continue
    v = tv[m]
    out[f'unmasked_relief_{lo:g}_{hi:g}'] = {
        'n': int(m.sum()), 'p25': float(np.percentile(v,25)),
        'p50': float(np.percentile(v,50)), 'p75': float(np.percentile(v,75)),
        'frac_at_1e-4': float(np.mean(np.isclose(v,1e-4,rtol=1e-3))),
        'damc_defined_frac': float(np.mean(np.isfinite(aq[m])))}
# and inside the band, for contrast
m = band & np.isfinite(tv)
out[f'unmasked_relief_0_{RELIEF_MAX:g}'] = {'n': int(m.sum()),
    'p25': float(np.percentile(tv[m],25)), 'p50': float(np.percentile(tv[m],50)),
    'p75': float(np.percentile(tv[m],75)),
    'frac_at_1e-4': float(np.mean(np.isclose(tv[m],1e-4,rtol=1e-3)))}
# does thickness_05min saturate at 2e4 where relief is ~0?
m = active & np.isfinite(tv) & np.isfinite(F)
out['frac_at_upper_clamp_2e4'] = float(np.mean(np.isclose(tv[m],2e4,rtol=1e-4)))
out['median_relief_where_at_upper_clamp'] = float(np.nanmedian(F[m & np.isclose(tv,2e4,rtol=1e-4)])) if (m & np.isclose(tv,2e4,rtol=1e-4)).any() else None
print(json.dumps(out, indent=1))
json.dump(out, open(args.out, 'w'), indent=1)
