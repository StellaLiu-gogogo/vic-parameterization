#!/usr/bin/env python
"""Build a coverage-matched parameter file for the equivalence window: zero out Cv
on any veg tile whose DELIVERED monthly forcing (lai/fcanopy/albedo) is non-finite
in any month, renormalise each cell's Cv to sum 1 over the surviving tiles, and
recompute Nveg.  Running the UNMODIFIED delivered veg files against these params
produces zero fallback, isolating the pure monthly-vs-daily read equivalence.
"""
import numpy as np
import netCDF4 as nc
import xarray as xr

OUTDIR = "/lustre/nobackup/WUR/ESG/liu297/vic_coupled/Simulation/monthly_veghist_realcase"
PARAMS = OUTDIR + "/params.nc"
VEGM = OUTDIR + "/veg_month_2019.nc"
OUT = OUTDIR + "/params_cov.nc"

# tiles with finite forcing in every month
m = nc.Dataset(VEGM)
finite = np.ones(m.variables["albedo"].shape[1:], dtype=bool)  # (veg,lat,lon)
for v in ["lai", "fcanopy", "albedo"]:
    a = np.ma.filled(m.variables[v][:], np.nan)  # (12,veg,lat,lon)
    finite &= np.isfinite(a).all(axis=0)
m.close()

par = xr.open_dataset(PARAMS).load()
Cv = par["Cv"].values.copy()            # (veg,lat,lon)
keep = np.isfinite(Cv) & (Cv > 0) & finite
Cv = np.where(keep, Cv, 0.0)
csum = Cv.sum(axis=0, keepdims=True)
# renormalise where any tile survives
good = csum[0] > 0
Cv = np.where(good[None, :, :], Cv / np.where(csum == 0, 1.0, csum), Cv)
par["Cv"].values[...] = Cv
nveg = (Cv > 0).sum(axis=0).astype("i4")
par["Nveg"].values[...] = nveg
par.to_netcdf(OUT)
par.close()

print("cells with no surviving tile (would be all-bare):", int((~good).sum()))
print("Nveg range:", int(nveg.min()), int(nveg.max()))
print("max |cellCvsum-1| over good cells:",
      float(np.max(np.abs(Cv.sum(0)[good] - 1.0))))
print("wrote", OUT)
