#!/usr/bin/env python
"""Build a real-data VIC image-driver equivalence case for year 2019:

  A. MONTH veg forcing  = a spatial cut of the delivered monthly file (12 records)
  B. daily-expanded veg = the SAME month values copied to every day of the month

Domain + parameters are cut (read-only) from the global natural bundle and the
global 5-arcmin domain, so the case is internally consistent.  Meteorology is
synthetic but identical for both runs.  Running VIC with A and B must give
bitwise-identical OUT_LAI / OUT_FCANOPY / OUT_ALBEDO / OUT_SWNET.

Only reads the frozen products and the delivered monthly file; writes only into
the case directory.
"""
import os
import numpy as np
import netCDF4 as nc
import xarray as xr

DOM = "/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_domain_nogl.nc"
BUN = "/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/outputs/natural/bundles/v2/vic_global_5min_natural_static_soil-v10_root-a_v2.nc"
MON = "/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/outputs/natural/veghist_monthly_barren_fallback_v1/natural_veghist_monthly_barren_fallback_v1_2019.nc"
OUTDIR = "/lustre/nobackup/WUR/ESG/liu297/vic_coupled/Simulation/monthly_veghist_realcase"

YEAR = 2019
I0, J0, N = 700, 1226, 6      # fully-active window (from find_window.py)
CAL = "standard"
UNITS = "days since %d-01-01 00:00:00" % YEAR
MONTH_LEN = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]  # 2019 is not a leap year


def month_first_days():
    off, acc = [], 0
    for n in MONTH_LEN:
        off.append(acc); acc += n
    return np.array(off, dtype="f8")


def time_coord(vals, name="time"):
    return xr.DataArray(np.asarray(vals, dtype="f8"), dims=(name,),
                        attrs={"units": UNITS, "calendar": CAL, "long_name": "time"})


def cut_domain_params():
    sel = dict(lat=slice(I0, I0 + N), lon=slice(J0, J0 + N))
    dom = xr.open_dataset(DOM).isel(**sel).load()
    par = xr.open_dataset(BUN).isel(**sel).load()
    # every cell active; run_cell must stay integer 1
    if "run_cell" in par:
        par["run_cell"] = xr.DataArray(np.ones(par["run_cell"].shape, dtype="i4"),
                                       dims=par["run_cell"].dims, attrs=par["run_cell"].attrs)
        par["run_cell"].encoding["dtype"] = "i4"
    if "mask" in dom:
        dom["mask"] = xr.DataArray(np.ones(dom["mask"].shape, dtype="i4"),
                                   dims=dom["mask"].dims, attrs=dom["mask"].attrs)
        dom["mask"].encoding["dtype"] = "i4"
    dpath = os.path.join(OUTDIR, "domain.nc")
    ppath = os.path.join(OUTDIR, "params.nc")
    dom.to_netcdf(dpath); par.to_netcdf(ppath)
    lat = par["lat"].values; lon = par["lon"].values
    dom.close(); par.close()
    return dpath, ppath, lat, lon


def write_met(lat, lon):
    prefix = os.path.join(OUTDIR, "met_")
    nday = sum(MONTH_LEN)
    doy = np.arange(nday, dtype="f4")
    season = np.sin(2 * np.pi * doy / nday).astype("f4")
    shape = (nday, len(lat), len(lon))
    ones = np.ones(shape, dtype="f4")
    seas = season[:, None, None] * ones
    t = np.arange(nday, dtype="f8")
    ds = xr.Dataset(
        {
            "tair":   (("time", "lat", "lon"), (15.0 + 10.0 * seas).astype("f4")),
            "prec":   (("time", "lat", "lon"), (2.0 + 2.0 * np.abs(seas)).astype("f4")),
            "psurf":  (("time", "lat", "lon"), (95.0 * ones).astype("f4")),
            "swdown": (("time", "lat", "lon"), (150.0 + 100.0 * seas).astype("f4")),
            "lwdown": (("time", "lat", "lon"), (300.0 + 30.0 * seas).astype("f4")),
            "vp":     (("time", "lat", "lon"), (1.0 + 0.5 * np.abs(seas)).astype("f4")),
            "wind":   (("time", "lat", "lon"), (2.5 * ones).astype("f4")),
        },
        coords={"time": time_coord(t), "lat": lat, "lon": lon},
    )
    ds.to_netcdf("%s%d.nc" % (prefix, YEAR))
    return prefix


def cut_veg_monthly_and_daily(lat, lon):
    """Read the delivered monthly file window; write MONTH file and daily-expanded
    file from the SAME 12 month arrays."""
    sel = dict(lat=slice(I0, I0 + N), lon=slice(J0, J0 + N))
    src = xr.open_dataset(MON).isel(**sel).load()
    nveg = src.sizes["veg_class"]
    lai = src["lai"].values.astype("f4")      # (12,veg,lat,lon)
    fcan = src["fcanopy"].values.astype("f4")
    alb = src["albedo"].values.astype("f4")
    veg = src["veg_class"].values
    src.close()

    dims = ("time", "veg_class", "lat", "lon")
    coords_m = {"time": time_coord(month_first_days()),
                "veg_class": veg, "lat": lat, "lon": lon}
    mon_prefix = os.path.join(OUTDIR, "veg_month_")
    xr.Dataset({"lai": (dims, lai), "fcanopy": (dims, fcan), "albedo": (dims, alb)},
               coords=coords_m).to_netcdf("%s%d.nc" % (mon_prefix, YEAR))

    # daily expansion: day -> month index
    day_month = np.concatenate([np.full(n, m, dtype=int) for m, n in enumerate(MONTH_LEN)])
    nday = day_month.size
    t_day = np.arange(nday, dtype="f8")
    coords_d = {"time": time_coord(t_day), "veg_class": veg, "lat": lat, "lon": lon}
    day_prefix = os.path.join(OUTDIR, "veg_daily_")
    xr.Dataset({"lai": (dims, lai[day_month]),
                "fcanopy": (dims, fcan[day_month]),
                "albedo": (dims, alb[day_month])},
               coords=coords_d).to_netcdf("%s%d.nc" % (day_prefix, YEAR))
    return mon_prefix, day_prefix, nveg


TEMPLATE = """\
# Real-data VIC image-driver equivalence case, year {year}.  monthly vs daily veg.
MODEL_STEPS_PER_DAY     1
SNOW_STEPS_PER_DAY      1
RUNOFF_STEPS_PER_DAY    1
STARTYEAR               {year}
STARTMONTH              1
STARTDAY                1
ENDYEAR                 {year}
ENDMONTH                12
ENDDAY                  31
CALENDAR                STANDARD

FULL_ENERGY             FALSE
CLOSE_ENERGY            FALSE
FROZEN_SOIL             FALSE
SNOW_BAND               TRUE
BASEFLOW                ARNO

DOMAIN                  {domain}
DOMAIN_TYPE             LAT     lat
DOMAIN_TYPE             LON     lon
DOMAIN_TYPE             MASK    mask
DOMAIN_TYPE             AREA    area
DOMAIN_TYPE             FRAC    frac
DOMAIN_TYPE             YDIM    lat
DOMAIN_TYPE             XDIM    lon

FORCE_TYPE              AIR_TEMP    tair      {met}
FORCE_TYPE              PREC        prec      {met}
FORCE_TYPE              PRESSURE    psurf     {met}
FORCE_TYPE              SWDOWN      swdown    {met}
FORCE_TYPE              LWDOWN      lwdown    {met}
FORCE_TYPE              VP          vp        {met}
FORCE_TYPE              WIND        wind      {met}
FORCE_TYPE              LAI         lai       {freq}{veg}
FORCE_TYPE              FCANOPY     fcanopy   {freq}{veg}
FORCE_TYPE              ALBEDO      albedo    {freq}{veg}

PARAMETERS              {params}
LAI_SRC                 FROM_VEGHIST
FCAN_SRC                FROM_VEGHIST
ALB_SRC                 FROM_VEGHIST
WFC_SRC                 FROM_VEGPARAM
NBARE                   1

RESULT_DIR              {resultdir}
OUTFILE                 {outfile}
OUT_FORMAT              NETCDF4
COMPRESS                FALSE
AGGFREQ                 NDAYS 1
OUTVAR                  OUT_LAI
OUTVAR                  OUT_FCANOPY
OUTVAR                  OUT_ALBEDO
OUTVAR                  OUT_SWNET
OUTVAR                  OUT_LWNET
OUTVAR                  OUT_LATENT
OUTVAR                  OUT_SENSIBLE
OUTVAR                  OUT_EVAP
OUTVAR                  OUT_RUNOFF
OUTVAR                  OUT_BASEFLOW
"""


def write_global(tag, veg_prefix, freq, domain, params, met):
    resultdir = os.path.join(OUTDIR, "result_%s" % tag)
    os.makedirs(resultdir, exist_ok=True)
    text = TEMPLATE.format(
        year=YEAR, domain=domain, params=params, met=met,
        veg=veg_prefix, freq=("%-9s " % freq) if freq else "",
        resultdir=resultdir, outfile="veg_%s" % tag)
    path = os.path.join(OUTDIR, "global_%s.txt" % tag)
    with open(path, "w") as f:
        f.write(text)
    return path


def main():
    os.makedirs(OUTDIR, exist_ok=True)
    domain, params, lat, lon = cut_domain_params()
    met = write_met(lat, lon)
    mon_prefix, day_prefix, nveg = cut_veg_monthly_and_daily(lat, lon)
    gm = write_global("month", mon_prefix, "MONTH", domain, params, met)
    gd = write_global("daily", day_prefix, "", domain, params, met)
    print("case dir :", OUTDIR)
    print("domain   :", domain)
    print("params   :", params, "(veg_class=%d, %dx%d)" % (nveg, len(lat), len(lon)))
    print("met      :", met)
    print("veg month:", mon_prefix, "-> global_month.txt")
    print("veg daily:", day_prefix, "-> global_daily.txt")
    print("globals  :", gm, gd)


if __name__ == "__main__":
    main()
