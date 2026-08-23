#!/usr/bin/env python
"""Create a no-fallback variant of the equivalence case: fill every non-finite
forcing value (identically in the monthly file and its daily expansion) so that
no tile ever needs the parameter-climatology fallback.  This isolates the pure
monthly-vs-daily READ equivalence from VIC's fallback code path.

Fill values (finite, in range): albedo=0.15, lai=0, fcanopy=0.  Because the fill
is pointwise and daily[day]=month[month], filling then expanding equals expanding
then filling, so the two files stay exact daily expansions of each other.
"""
import os
import numpy as np
import netCDF4 as nc
import xarray as xr

OUTDIR = "/lustre/nobackup/WUR/ESG/liu297/vic_coupled/Simulation/monthly_veghist_realcase"
YEAR = 2019
FILL = {"lai": 0.0, "fcanopy": 0.0, "albedo": 0.15}


def fill_ds(path_in, path_out):
    ds = xr.open_dataset(path_in).load()
    for v, fv in FILL.items():
        arr = ds[v].values
        arr = np.where(np.isfinite(arr), arr, np.float32(fv)).astype("f4")
        ds[v].values[...] = arr
    ds.to_netcdf(path_out)
    ds.close()


def main():
    fill_ds(os.path.join(OUTDIR, "veg_month_%d.nc" % YEAR),
            os.path.join(OUTDIR, "vegf_month_%d.nc" % YEAR))
    fill_ds(os.path.join(OUTDIR, "veg_daily_%d.nc" % YEAR),
            os.path.join(OUTDIR, "vegf_daily_%d.nc" % YEAR))

    # sanity: the filled daily must equal the filled month expanded
    mlen = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    daymon = np.concatenate([np.full(n, m) for m, n in enumerate(mlen)])
    m = nc.Dataset(os.path.join(OUTDIR, "vegf_month_%d.nc" % YEAR))
    d = nc.Dataset(os.path.join(OUTDIR, "vegf_daily_%d.nc" % YEAR))
    ok = True
    for v in FILL:
        a = m.variables[v][:][daymon]
        b = d.variables[v][:]
        if not np.array_equal(a, b):
            ok = False
        if np.isfinite(m.variables[v][:]).all() is False:
            ok = False
    print("filled files consistent (daily==expand(month)):", ok)
    print("any NaN left month:", bool((~np.isfinite(m.variables['albedo'][:])).any()),
          "daily:", bool((~np.isfinite(d.variables['albedo'][:])).any()))
    m.close(); d.close()

    # write configs pointing at the filled files
    for tag, prefix, freq in (("monthf", "vegf_month_", "MONTH"),
                              ("dailyf", "vegf_daily_", "")):
        g_src = os.path.join(OUTDIR, "global_%s.txt" % ("month" if freq else "daily"))
        with open(g_src) as f:
            txt = f.read()
        txt = txt.replace("veg_month_", "vegf_month_").replace("veg_daily_", "vegf_daily_")
        txt = txt.replace("RESULT_DIR              %s/result_%s"
                          % (OUTDIR, "month" if freq else "daily"),
                          "RESULT_DIR              %s/result_%s" % (OUTDIR, tag))
        txt = txt.replace("OUTFILE                 veg_%s" % ("month" if freq else "daily"),
                          "OUTFILE                 vegf_%s" % ("month" if freq else "daily"))
        os.makedirs(os.path.join(OUTDIR, "result_%s" % tag), exist_ok=True)
        with open(os.path.join(OUTDIR, "global_%s.txt" % tag), "w") as f:
            f.write(txt)
    print("wrote global_monthf.txt, global_dailyf.txt")


if __name__ == "__main__":
    main()
