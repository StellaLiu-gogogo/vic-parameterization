#!/usr/bin/env python
"""Find a small fully-active NxN window on the global 5-arcmin grid where the
natural bundle has Nveg>0 and Cv sums to 1, for the VIC end-to-end equivalence
test.  Prints lat/lon index offsets.
"""
import numpy as np, netCDF4 as nc
DOM = "/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_domain_nogl.nc"
BUN = "/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/outputs/natural/bundles/v2/vic_global_5min_natural_static_soil-v10_root-a_v2.nc"
N = 6

d = nc.Dataset(DOM); mask = np.ma.filled(d.variables["mask"][:], 0).astype(int); d.close()
b = nc.Dataset(BUN)
Nveg = np.ma.filled(b.variables["Nveg"][:], -9999)
Cv = np.ma.filled(b.variables["Cv"][:], np.nan)  # (14,lat,lon)
b.close()
cvsum = np.nansum(Cv, axis=0)

nlat, nlon = mask.shape
# search a mid-latitude band for a clean window
for i in range(700, 1000):
    for j in range(0, nlon - N):
        sub_mask = mask[i:i+N, j:j+N]
        sub_nveg = Nveg[i:i+N, j:j+N]
        sub_sum = cvsum[i:i+N, j:j+N]
        if (sub_mask > 0).all() and (sub_nveg > 0).all() and np.all(np.abs(sub_sum - 1.0) < 1e-4):
            d2 = nc.Dataset(DOM); lat = d2.variables["lat"][:]; lon = d2.variables["lon"][:]; d2.close()
            print("WINDOW i0=%d j0=%d  lat=[%.4f..%.4f] lon=[%.4f..%.4f]"
                  % (i, j, lat[i], lat[i+N-1], lon[j], lon[j+N-1]))
            print("Nveg:", sub_nveg.tolist())
            print("cvsum range:", float(sub_sum.min()), float(sub_sum.max()))
            raise SystemExit(0)
print("NO WINDOW FOUND")
