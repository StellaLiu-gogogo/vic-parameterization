"""What a thinner fallback thickness would and would not change, exactly.

Under --icelltype 0 the layer bottom elevation does not enter the flow equation
at all: the cell is confined, its saturated thickness is the layer thickness,
and the head may sink below the bottom without dewatering. So the ONLY way the
fallback thickness reaches the computed head is through transmissivity.

build_npf sets k = max(KD_MIN, k_raw*thick)/thick, so the transmissivity the
solver actually sees is max(KD_MIN, k_raw*thick) per layer. Where that floor
already binds at 200 m it binds harder at 50 m, and the transmissivity is
*bit-identical* -- those cells cannot respond to the change at all. This script
counts them, and prices the change where it is not floored.
"""
import argparse
import json

import numpy as np
import xarray as xr

TOP_LAYER_FRACTION, KD_MIN, KH_MIN = 0.1, 30.0, 0.01     # match mf6_steady_state.py
RHO, MU, G = 1000.0, 0.001, 9.81
P = (25, 50, 75)


def parse_args():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--domain', required=True)
    p.add_argument('--domain-var', default='mask')
    p.add_argument('--mf-input', required=True,
                   help='directory holding aqdepth/ksat/dem rasters')
    p.add_argument('--heads', default=None,
                   help='optional steady-state head netCDF, to count cells whose '
                        'head would fall below the thinner aquifer bottom')
    p.add_argument('--heads-var', default='gwl_l2')
    p.add_argument('--thicknesses', default='200,50,20',
                   help='fallback thicknesses to price, in m; the first is the '
                        'reference the others are compared against')
    p.add_argument('--out', required=True)
    return p.parse_args()


args = parse_args()
MF = args.mf_input
CANDIDATES = [float(x) for x in args.thicknesses.split(',')]

dom = xr.open_dataset(args.domain)[args.domain_var]
active = np.nan_to_num(dom.values, nan=0) == 1
g = lambda f, v='Band1': xr.open_dataset(f'{MF}/{f}')[v].values.astype('float64')
aq  = g('aqdepth_ini_oc.nc')
gap  = active & ~np.isfinite(aq)
have = active & np.isfinite(aq)
dem = g('dem_ini_oc.nc', 'elev')
to_K = lambda lk: RHO * (10.0**lk) * (G/MU) * 86400.0
kb, kct, kcb = to_K(g('ksat_log_oc.nc')), to_K(g('ksat_l2_conf_log_oc.nc')), to_K(g('ksat_l1_conf_log_oc.nc'))
k_top = np.clip(np.where(np.isfinite(kct), kct, kb), KH_MIN, None)
k_bot = np.clip(np.where(np.isfinite(kcb), kcb, kb), KH_MIN, None)
h = (xr.open_dataset(args.heads)[args.heads_var].values.astype('float64')
     if args.heads else np.full(aq.shape, np.nan))

# only cells where the conductivity is defined can be compared
ok = gap & np.isfinite(k_top) & np.isfinite(k_bot)
out = {'gap_cells': int(gap.sum()), 'gap_cells_with_k': int(ok.sum()),
       'domain': int(active.sum()),
       'note': 'transmissivity T = max(KD_MIN, k_top*0.1D) + max(KD_MIN, k_bot*0.9D)'}

def T_of(D):
    tt, tb = D*TOP_LAYER_FRACTION, D*(1-TOP_LAYER_FRACTION)
    return (np.maximum(KD_MIN, k_top*tt) + np.maximum(KD_MIN, k_bot*tb),
            k_top*tt, k_bot*tb)

T_REF = CANDIDATES[0]
T200, _, _ = T_of(T_REF)
for D in CANDIDATES:
    T, kdt, kdb = T_of(D)
    e = {'thickness_m': D}
    e |= {f'T_p{p}': float(np.percentile(T[ok], p)) for p in P}
    e['frac_top_floored'] = float(np.mean(kdt[ok] < KD_MIN))
    e['frac_bot_floored'] = float(np.mean(kdb[ok] < KD_MIN))
    e['frac_T_at_2xKDMIN'] = float(np.mean(np.isclose(T[ok], 2*KD_MIN)))
    unchanged = np.isclose(T[ok], T200[ok], rtol=1e-12)
    e[f'frac_T_identical_to_{T_REF:g}m'] = float(np.mean(unchanged))
    if D != T_REF:
        r = (T[ok]/T200[ok])[~unchanged]
        e['n_T_changed'] = int((~unchanged).sum())
        e |= {f'T_ratio_vs_ref_p{p}_where_changed': float(np.percentile(r, p)) for p in P}
    bot = dem - D
    e['head_below_bottom_at_frozen_heads'] = int(np.sum(gap & np.isfinite(h) & (h < bot)))
    e['frac_gap_head_below_bottom'] = float(e['head_below_bottom_at_frozen_heads']/gap.sum())
    out[f'D_{D:g}'] = e

# same floor diagnostic on the cells that DO have a thickness, for contrast
tt, tb = aq*TOP_LAYER_FRACTION, aq*(1-TOP_LAYER_FRACTION)
hv = have & np.isfinite(k_top) & np.isfinite(k_bot)
out['have_frac_top_floored'] = float(np.mean((k_top*tt)[hv] < KD_MIN))
out['have_frac_bot_floored'] = float(np.mean((k_bot*tb)[hv] < KD_MIN))
out['have_frac_T_at_2xKDMIN'] = float(np.mean(
    ((k_top*tt)[hv] < KD_MIN) & ((k_bot*tb)[hv] < KD_MIN)))
out['gap_wtd_p50_at_given_heads'] = float(np.nanmedian((dem-h)[gap]))
# distinct conductivity values behind all this (ksat_log is a 7-class lookup)
out['k_bulk_unique_in_gap'] = sorted(float(x) for x in np.unique(kb[ok]))[:12]
print(json.dumps(out, indent=1))
json.dump(out, open(args.out, 'w'), indent=1)
