#!/usr/bin/env python
"""Prove whether the static_climatology product used for the 1979-2002 backfill
equals mean(2003-2022 dynamic_monthly) per month/class/grid, as the locked §5 rule
requires.  Computes, globally, for each variable and month:

  - nanmean over the 20 years (average over available/finite years)
  - simple mean over the 20 years (NaN if any year is NaN)

and compares each to the static_climatology product.  Reports the max absolute
difference and the number of tiles that differ by more than 1e-5, restricted to
tiles where the static_climatology is finite (the tiles the backfill actually
writes).  Runs one variable, one month at a time to stay well under the 16 GiB cap.
"""
import numpy as np, netCDF4 as nc, warnings, sys
warnings.filterwarnings("ignore")
BASE = "/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/outputs/vegetation/final_vic14/"
EPS = 1e-5


def run(var):
    dyn = nc.Dataset(BASE + "%s_VIC14_dynamic_monthly_2003_2022_domain_nogl.nc" % var)
    clim = nc.Dataset(BASE + "%s_VIC14_static_climatology_2003_2022_domain_nogl.nc" % var)
    dv = dyn.variables[var]; dv.set_auto_mask(False)
    cv = clim.variables[var]; cv.set_auto_mask(False)
    nan_max = 0.0; simp_max = 0.0
    nan_ndiff = 0; simp_ndiff = 0; clim_finite_total = 0
    for m in range(12):
        # accumulate over 20 years for month m
        ssum = np.zeros((14, 1680, 4320), dtype="f8")
        scnt = np.zeros((14, 1680, 4320), dtype="f8")
        any_nan = np.zeros((14, 1680, 4320), dtype=bool)
        for y in range(20):
            a = dv[y * 12 + m].astype("f8")   # (14,1680,4320)
            fin = np.isfinite(a)
            ssum += np.where(fin, a, 0.0)
            scnt += fin
            any_nan |= ~fin
        nanmean = np.where(scnt > 0, ssum / np.where(scnt == 0, 1, scnt), np.nan)
        simplemean = np.where(any_nan, np.nan, ssum / 20.0)
        c = cv[m].astype("f8")                # static_climatology month m
        cfin = np.isfinite(c)
        clim_finite_total += int(cfin.sum())
        # nanmean vs clim (where clim finite AND nanmean finite)
        both = cfin & np.isfinite(nanmean)
        if both.any():
            d = np.abs(nanmean[both] - c[both])
            nan_max = max(nan_max, float(d.max()))
            nan_ndiff += int((d > EPS).sum())
        bs = cfin & np.isfinite(simplemean)
        if bs.any():
            d = np.abs(simplemean[bs] - c[bs])
            simp_max = max(simp_max, float(d.max()))
            simp_ndiff += int((d > EPS).sum())
        print("  %s month %2d done" % (var, m + 1), flush=True)
    dyn.close(); clim.close()
    print("== %s ==" % var, flush=True)
    print("  clim finite tiles (12 mo sum): %d" % clim_finite_total, flush=True)
    print("  NANMEAN(dynamic) vs static_clim : max|diff|=%.6g  tiles>%g: %d" %
          (nan_max, EPS, nan_ndiff), flush=True)
    print("  SIMPLEMEAN(dynamic) vs static_clim: max|diff|=%.6g  tiles>%g: %d" %
          (simp_max, EPS, simp_ndiff), flush=True)


if __name__ == "__main__":
    for var in (sys.argv[1:] or ["lai", "fcanopy", "albedo"]):
        run(var)
    print("DONE", flush=True)
