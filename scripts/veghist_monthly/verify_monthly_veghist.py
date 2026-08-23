#!/usr/bin/env python
"""Verify the monthly VIC vegetation-history forcing files against the §4 contract
and the §8 active-tile checks.  Emits a JSON summary.

Checks per file/year:
  1. dims: time==12, veg_class==NVEG, var dim order (time,veg_class,lat,lon)
  2. time: 12 first-of-month timestamps, in order, no dup/gap, 00:00
  3. time units "days since <..>", calendar standard
  4. lat/lon identical to the domain
  5. value ranges: LAI in [0,20], fcanopy/albedo in [0,1] on finite points
  6. active-tile finiteness:
       - dynamic run (per-year Cv, years 2003-2019; static Cv for 1979-2002):
         0 non-finite at active tiles
       - static run (static Cv all years): count non-finite (expected >0 in
         observed years for albedo -> reported, VIC falls back to climatology)
"""
import os, sys, json, argparse
import numpy as np
import netCDF4 as nc
import cftime

OUT = "/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/outputs/natural/veghist_monthly_barren_fallback_v1/"
PREFIX = "natural_veghist_monthly_barren_fallback_v1_"
DOM = "/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_domain_nogl.nc"
CVDIR = "/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/outputs/natural/cv/"
CVD = CVDIR + "MCD12Q1_LC_Type2_Cv_VIC14_dynamic_annual_2003_2022_domain_nogl_cv_gt_0p001_barren_fallback_v1.nc"
CVS = CVDIR + "MCD12Q1_LC_Type2_Cv_VIC14_static_2003_2022_domain_nogl_cv_gt_0p001_barren_fallback_v1.nc"
VARS = ["lai", "fcanopy", "albedo"]
RANGE = {"lai": (0.0, 20.0), "fcanopy": (0.0, 1.0), "albedo": (0.0, 1.0)}
NVEG = 14


def load_static_active():
    cs = nc.Dataset(CVS); Cv = cs.variables["Cv"][:]; cs.close()
    Cv = np.ma.filled(Cv, np.nan)
    return np.isfinite(Cv) & (Cv > 0)


def load_dyn_active(year):
    dc = nc.Dataset(CVD)
    yrs = dc.variables["year"][:]
    idx = int(np.where(yrs == year)[0][0])
    Cv = np.ma.filled(dc.variables["Cv"][idx], np.nan)
    dc.close()
    return np.isfinite(Cv) & (Cv > 0)


def check_file(year, lat0, lon0, static_active):
    path = OUT + "%s%d.nc" % (PREFIX, year)
    r = {"year": year, "file": os.path.basename(path), "ok": True, "problems": []}
    d = nc.Dataset(path)
    # dims
    if len(d.dimensions["time"]) != 12:
        r["problems"].append("time!=12"); r["ok"] = False
    if len(d.dimensions["veg_class"]) != NVEG:
        r["problems"].append("veg_class!=%d" % NVEG); r["ok"] = False
    # time
    tv = d.variables["time"]
    units = tv.units; cal = tv.calendar
    if not units.lower().startswith("days since"):
        r["problems"].append("time units not days-since: %s" % units); r["ok"] = False
    if cal.lower() != "standard":
        r["problems"].append("calendar!=standard: %s" % cal); r["ok"] = False
    dts = cftime.num2date(tv[:], units, cal)
    exp = [(m + 1) for m in range(12)]
    got_m = [dt.month for dt in dts]
    if got_m != exp:
        r["problems"].append("months not 1..12 in order: %s" % got_m); r["ok"] = False
    if any((dt.day != 1 or dt.hour != 0 or dt.minute != 0 or dt.second != 0) for dt in dts):
        r["problems"].append("timestamps not first-of-month 00:00"); r["ok"] = False
    if len(set((dt.year, dt.month) for dt in dts)) != 12:
        r["problems"].append("duplicate/missing months"); r["ok"] = False
    if any(dt.year != year for dt in dts):
        r["problems"].append("year mismatch in timestamps"); r["ok"] = False
    # coords: VIC checks with assert_close_double(rtol=0, atol=0.01) per gridcell
    dlat_max = float(np.max(np.abs(d.variables["lat"][:] - lat0)))
    dlon_max = float(np.max(np.abs(d.variables["lon"][:] - lon0)))
    if dlat_max > 0.01:
        r["problems"].append("lat off domain by %.3g (>0.01)" % dlat_max); r["ok"] = False
    if dlon_max > 0.01:
        r["problems"].append("lon off domain by %.3g (>0.01)" % dlon_max); r["ok"] = False
    r["lat_lon_maxdiff"] = [dlat_max, dlon_max]
    # var dims + ranges + active-tile finiteness
    dyn_active = load_dyn_active(year if year >= 2003 else 2003) if year >= 2003 else static_active
    # for backfill (<2003) dynamic run repeats static Cv -> use static_active as "dyn"
    per = {}
    for var in VARS:
        v = d.variables[var]; v.set_auto_mask(False)
        if v.dimensions != ("time", "veg_class", "lat", "lon"):
            r["problems"].append("%s dims %s" % (var, v.dimensions)); r["ok"] = False
        lo, hi = RANGE[var]
        nan_dyn = 0; nan_stat = 0; rng_bad = 0
        for m in range(12):
            s = v[m]  # (14,lat,lon)
            fin = np.isfinite(s)
            vals = s[fin]
            rng_bad += int(((vals < lo) | (vals > hi)).sum())
            nan_dyn += int((dyn_active & ~fin).sum())
            nan_stat += int((static_active & ~fin).sum())
        per[var] = {"nonfinite_at_dyn_active": nan_dyn,
                    "nonfinite_at_static_active": nan_stat,
                    "out_of_range_finite": rng_bad}
        if nan_dyn != 0:
            r["problems"].append("%s: %d non-finite at dynamic-active tiles" % (var, nan_dyn))
            r["ok"] = False
        if rng_bad != 0:
            r["problems"].append("%s: %d finite values out of range" % (var, rng_bad))
            r["ok"] = False
    r["per_var"] = per
    r["time_units"] = units
    d.close()
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--years", default="1979-2019")
    ap.add_argument("--json", default=None)
    a = ap.parse_args()
    if "-" in a.years:
        y0, y1 = map(int, a.years.split("-")); years = list(range(y0, y1 + 1))
    else:
        years = [int(x) for x in a.years.split(",")]
    dm = nc.Dataset(DOM); lat0 = dm.variables["lat"][:]; lon0 = dm.variables["lon"][:]; dm.close()
    static_active = load_static_active()
    results = []
    allok = True
    for y in years:
        r = check_file(y, lat0, lon0, static_active)
        allok = allok and r["ok"]
        print("%d: %s %s" % (y, "OK" if r["ok"] else "FAIL",
              "" if r["ok"] else "; ".join(r["problems"])), flush=True)
        results.append(r)
    summary = {"all_ok": allok, "n_years": len(years), "results": results}
    if a.json:
        with open(a.json, "w") as f:
            json.dump(summary, f, indent=2)
    print("ALL_OK" if allok else "SOME_FAIL")


if __name__ == "__main__":
    main()
