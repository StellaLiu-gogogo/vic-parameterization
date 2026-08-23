#!/usr/bin/env python
"""Data-level equivalence check: for a given year, the monthly file must equal the
reviewed daily candidate sampled at the first of each month, at every finite
point -- and additionally have NO non-finite values at active tiles (where the
daily candidate may still carry residual NaNs that we fixed).

Prints, per variable:
  n_both_finite, maxdiff (expect 0),
  cells finite-in-monthly-but-NaN-in-daily (our barren-fallback fixes),
  cells finite-in-daily-but-NaN-in-monthly (must be 0).
"""
import sys
import numpy as np
import netCDF4 as nc

MON = "/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/outputs/natural/veghist_monthly_barren_fallback_v1/natural_veghist_monthly_barren_fallback_v1_%d.nc"
DAY = "/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/outputs/natural/veghist_daily_barren_fallback_v1/natural_veghist_barren_fallback_v1_%d.nc"
VARS = ["lai", "fcanopy", "albedo"]


def is_leap(y):
    return (y % 4 == 0) and (y % 100 != 0 or y % 400 == 0)


def first_of_month_doy(y):
    ml = [31, 29 if is_leap(y) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    off, acc = [], 0
    for n in ml:
        off.append(acc); acc += n
    return off


def main():
    year = int(sys.argv[1])
    firsts = first_of_month_doy(year)
    dm = nc.Dataset(MON % year)
    dd = nc.Dataset(DAY % year)
    for var in VARS:
        vm = dm.variables[var]; vm.set_auto_mask(False)
        vd = dd.variables[var]; vd.set_auto_mask(False)
        nb = 0; md = 0.0; only_m = 0; only_d = 0
        for m in range(12):
            a = vm[m]                     # monthly month m
            b = vd[firsts[m]]             # daily first-of-month m
            fa = np.isfinite(a); fb = np.isfinite(b)
            both = fa & fb; nb += int(both.sum())
            if both.any():
                md = max(md, float(np.max(np.abs(a[both] - b[both]))))
            only_m += int((fa & ~fb).sum())
            only_d += int((fb & ~fa).sum())
        print("%-8s year %d: n_both=%d maxdiff=%g  monthly-only-finite=%d  daily-only-finite=%d"
              % (var, year, nb, md, only_m, only_d), flush=True)
    dm.close(); dd.close()
    print("DONE")


if __name__ == "__main__":
    main()
