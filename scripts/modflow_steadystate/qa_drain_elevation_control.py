"""Is the deep water table in the fallback cells set by the aquifer, or by the drain?

Under --icelltype 0 a cell's head is pulled toward whichever head-dependent
boundary it can reach. DRN covers essentially every land cell at the floodplain
elevation, and in steep terrain a 5 arcmin cell's floodplain elevation is the
valley floor, hundreds of metres below the cell's mean surface. If the reported
"water table depth" is really just that sub-grid relief, then WTD should track
(top - drain elevation), not the aquifer thickness.
"""
import argparse
import json

import numpy as np
import xarray as xr

ap = argparse.ArgumentParser(description=__doc__,
                             formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--domain', required=True)
ap.add_argument('--domain-var', default='mask')
ap.add_argument('--aqdepth', required=True)
ap.add_argument('--aqdepth-var', default='Band1')
ap.add_argument('--dem', required=True)
ap.add_argument('--dem-var', default='elev')
ap.add_argument('--riv-drn-params', required=True,
                help='the run\'s *_riv_drn_params.nc')
ap.add_argument('--wtd', required=True, help='the run\'s *_wtd.nc')
ap.add_argument('--fallback-thickness', type=float, default=200.0,
                help='the uniform thickness used where aqdepth is missing, to '
                     'count drains that sit below the aquifer bottom')
ap.add_argument('--out', required=True)
args = ap.parse_args()

dom = xr.open_dataset(args.domain)[args.domain_var]
act = np.nan_to_num(dom.values, nan=0) == 1
aq = xr.open_dataset(args.aqdepth)[args.aqdepth_var].values.astype('float64')
dem = xr.open_dataset(args.dem)[args.dem_var].values.astype('float64')
p = xr.open_dataset(args.riv_drn_params)
de=p['drn_elev'].values.astype('float64'); rs=p['riv_stage'].values.astype('float64')
isriv=p['riv_is_river'].values.astype('float64')
wtd=xr.open_dataset(args.wtd)
wv=wtd[[k for k in wtd.data_vars][0]].values.astype('float64')
gap=act&~np.isfinite(aq); have=act&np.isfinite(aq)
# how far below the cell top does the model put its drain / river?
d_drop=dem-de; r_drop=dem-rs
def q(x,m,lbl):
    v=x[m&np.isfinite(x)]
    if v.size==0: return {'label':lbl,'n':0}
    p_=np.percentile(v,[5,25,50,75,95])
    return {'label':lbl,'n':int(v.size),'mean':float(v.mean()),
            **{f'p{k}':float(t) for k,t in zip([5,25,50,75,95],p_)}}
out={'drn_drop_below_top':{'gap':q(d_drop,gap,'gap'),'have':q(d_drop,have,'have')},
     'riv_drop_below_top':{'gap':q(r_drop,gap,'gap'),'have':q(r_drop,have,'have')},
     'wtd':{'gap':q(wv,gap,'gap'),'have':q(wv,have,'have')}}
# does WTD track the drain drop?
for lbl,m in [('gap',gap),('have',have)]:
    s=m&np.isfinite(wv)&np.isfinite(d_drop)
    x,y=d_drop[s],wv[s]
    out[f'corr_wtd_vs_drndrop_{lbl}']=float(np.corrcoef(x,y)[0,1])
    out[f'median_wtd_minus_drndrop_{lbl}']=float(np.median(y-x))
    out[f'frac_wtd_within_10m_of_drndrop_{lbl}']=float(np.mean(np.abs(y-x)<10))
    out[f'frac_wtd_within_50m_of_drndrop_{lbl}']=float(np.mean(np.abs(y-x)<50))
    # and against the aquifer thickness, for contrast
    if lbl=='have':
        s2=m&np.isfinite(wv)&np.isfinite(aq)
        out['corr_wtd_vs_thickness_have']=float(np.corrcoef(aq[s2],wv[s2])[0,1])
out['n_drn_cells_in_domain']=int(np.sum(act&np.isfinite(de)))
out['n_true_river_cells']=int(np.sum(act&(isriv==1)))
out['fallback_thickness_m']=args.fallback_thickness
out['frac_gap_drn_below_aquifer_bottom']=float(np.mean(d_drop[gap] > args.fallback_thickness))
out['frac_have_drn_below_aquifer_bottom']=float(np.nanmean(d_drop[have] > aq[have]))
print(json.dumps(out,indent=1))
json.dump(out, open(args.out, 'w'), indent=1)
