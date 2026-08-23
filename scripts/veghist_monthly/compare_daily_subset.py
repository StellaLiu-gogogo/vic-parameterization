#!/usr/bin/env python
"""Fast confirmation that the monthly file equals the reviewed daily candidate at
the first of each month, on a spatial subset (cheap daily reads).  Also confirms
the monthly product has no active-tile NaN where the daily candidate did.
"""
import sys
import numpy as np
import netCDF4 as nc

MON = "/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/outputs/natural/veghist_monthly_barren_fallback_v1/natural_veghist_monthly_barren_fallback_v1_%d.nc"
DAY = "/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/outputs/natural/veghist_daily_barren_fallback_v1/natural_veghist_barren_fallback_v1_%d.nc"
VARS = ["lai", "fcanopy", "albedo"]
LA = slice(700, 900); LO = slice(0, 4320)   # a 200-row mid-latitude band, all lon


def is_leap(y):
    return (y % 4 == 0) and (y % 100 != 0 or y % 400 == 0)


def firsts(y):
    ml = [31, 29 if is_leap(y) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    off, acc = [], 0
    for n in ml:
        off.append(acc); acc += n
    return off


def main():
    year = int(sys.argv[1])
    fs = firsts(year)
    dm = nc.Dataset(MON % year); dd = nc.Dataset(DAY % year)
    for var in VARS:
        vm = dm.variables[var]; vm.set_auto_mask(False)
        vd = dd.variables[var]; vd.set_auto_mask(False)
        nb = md = 0.0; only_m = 0; only_d = 0
        for m in range(12):
            a = vm[m, :, LA, LO]
            b = vd[fs[m], :, LA, LO]
            fa = np.isfinite(a); fb = np.isfinite(b)
            both = fa & fb; nb += int(both.sum())
            if both.any():
                md = max(md, float(np.max(np.abs(a[both] - b[both]))))
            only_m += int((fa & ~fb).sum()); only_d += int((fb & ~fa).sum())
        print("%-8s %d: n_both=%d maxdiff=%g  monthly_only_finite=%d  daily_only_finite=%d"
              % (var, year, int(nb), md, only_m, only_d), flush=True)
    dm.close(); dd.close(); print("DONE", flush=True)


if __name__ == "__main__":
    main()
