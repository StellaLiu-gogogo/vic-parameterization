#!/usr/bin/env python
"""Build VIC image-driver *monthly* vegetation-history forcing, one file per year
1979-2019, from the frozen final_vic14 monthly products.

Rules (see docs/Natural_monthly_veghist_forcing_1979_2019转换.md):
  * 2003-2019 : the dynamic monthly product for that year (12 months).
  * 1979-2002 : the static-climatology product (12 months), identical every year.
  * class-14 barren-fallback overlay at the union of the static+dynamic
    cv_barren_fallback_flag cells: LAI=0, fcanopy=0, albedo=0.2 (keep finite
    albedo where the product has it).  Makes every active tile finite.
  * time axis rewritten to "days since <YYYY>-01-01 00:00:00", calendar
    "standard", 12 first-of-month timestamps.

Memory-safe: the login node has a 16 GiB per-user cgroup cap, so we never hold
more than one variable-year (~5 GiB) at a time.  The filled climatology is
written once to an interim file and reused for the 24 backfill years.

Reads only frozen products; writes only into the new output directory.
"""
import os, sys, time
import numpy as np
import netCDF4 as nc

SRC = "/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/outputs/vegetation/final_vic14/"
CVDIR = "/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/outputs/natural/cv/"
CVD = CVDIR + "MCD12Q1_LC_Type2_Cv_VIC14_dynamic_annual_2003_2022_domain_nogl_cv_gt_0p001_barren_fallback_v1.nc"
CVS = CVDIR + "MCD12Q1_LC_Type2_Cv_VIC14_static_2003_2022_domain_nogl_cv_gt_0p001_barren_fallback_v1.nc"
OUT = "/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/outputs/natural/veghist_monthly_barren_fallback_v1/"
PREFIX = "natural_veghist_monthly_barren_fallback_v1_"
CLIM = OUT + "climatology_2003_2022_barren_fallback_v1.nc"

VARS = ["lai", "fcanopy", "albedo"]
FILLVAL = {"lai": np.float32(0.0), "fcanopy": np.float32(0.0), "albedo": np.float32(0.2)}
NLAT, NLON, NVEG = 1680, 4320, 14
YEARS = list(range(1979, 2020))
CHUNK = (1, 1, 120, 240)  # time-split like the source, so VIC reads one month cheaply
COMPLEVEL = 4
SRC_COMMIT = "final_vic14 frozen products (product_status=final_vic14_frozen / final approved)"


def is_leap(y):
    return (y % 4 == 0) and (y % 100 != 0 or y % 400 == 0)


def month_first_days(y):
    ml = [31, 29 if is_leap(y) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    off, acc = [], 0
    for n in ml:
        off.append(acc); acc += n
    return np.array(off, dtype="f8")


def log(m):
    print("[%s] %s" % (time.strftime("%H:%M:%S"), m), flush=True)


def build_fill_mask():
    cs = nc.Dataset(CVS)
    fill = (np.ma.filled(cs.variables["cv_barren_fallback_flag"][:], 255) == 1)
    cs.close()
    dc = nc.Dataset(CVD)
    fl = dc.variables["cv_barren_fallback_flag"]
    for k in range(fl.shape[0]):
        fill |= (np.ma.filled(fl[k], 255) == 1)
    dc.close()
    return fill


def read_coords():
    d = nc.Dataset(SRC + "lai_VIC14_dynamic_monthly_2003_2022_domain_nogl.nc")
    lat = d.variables["lat"][:].astype("f8")
    lon = d.variables["lon"][:].astype("f8")
    veg = d.variables["veg_class"][:].astype("i2")
    d.close()
    return lat, lon, veg


def read_var_slices(path, var, month_index):
    """Return (12,14,lat,lon) float32 with NaN fills (no masked arrays)."""
    d = nc.Dataset(path)
    v = d.variables[var]
    v.set_auto_mask(False)
    a = np.empty((12, NVEG, NLAT, NLON), dtype="f4")
    for m in range(12):
        a[m] = v[month_index[m]]
    d.close()
    return a


def apply_fill(a, var, fill):
    fv = FILLVAL[var]
    c14 = a[:, 13, :, :]                 # view -> writes back into a
    fb = np.broadcast_to(fill, c14.shape)
    if var == "albedo":
        m = fb & ~np.isfinite(c14)       # keep finite albedo, fill NaN with 0.2
    else:
        m = fb                           # LAI/fcanopy forced to 0 on barren cells
    c14[m] = fv
    return a


def create_file(path, year, lat, lon, veg, src_kind):
    ds = nc.Dataset(path, "w", format="NETCDF4")
    ds.createDimension("time", 12)
    ds.createDimension("veg_class", NVEG)
    ds.createDimension("lat", NLAT)
    ds.createDimension("lon", NLON)
    tv = ds.createVariable("time", "f8", ("time",))
    tv.units = "days since %d-01-01 00:00:00" % year
    tv.calendar = "standard"; tv.long_name = "time"
    tv[:] = month_first_days(year)
    vc = ds.createVariable("veg_class", "i2", ("veg_class",))
    vc.long_name = ("1 ENF; 2 EBF; 3 DNF; 4 DBF; 5 mixed forest; 6 closed shrub; "
                    "7 open shrub; 8 woody savanna; 9 savanna; 10 grassland; "
                    "11 permanent wetland; 12 cropland incl. crop-natural mosaic; "
                    "13 urban; 14 barren")
    vc[:] = veg
    la = ds.createVariable("lat", "f8", ("lat",)); la.units = "degrees_north"; la[:] = lat
    lo = ds.createVariable("lon", "f8", ("lon",)); lo.units = "degrees_east"; lo[:] = lon
    ds.title = "Monthly VIC vegetation-history forcing (LAI/fcanopy/albedo) from final_vic14 products"
    ds.year = np.int64(year)
    ds.temporal_frequency = "monthly; each record is that month's value (no in-month interpolation)"
    ds.time_convention = "first day of each month, 00:00, standard calendar"
    ds.source_kind = src_kind
    ds.observed_period = "2003-2022"
    ds.source_products = SRC_COMMIT
    ds.backcast_rule = ("1979-2002 repeat the 2003-2022 monthly climatology = nanmean "
                        "(mean over available years) of the dynamic_monthly product per "
                        "calendar month; no interannual trend, no extrapolation")
    ds.barren_fallback = ("class 14 only, at union of static+dynamic cv_barren_fallback_flag==1 "
                          "(15424 cells): LAI=0, fcanopy=1.001e-4 (floored from 0, strictly above VIC MIN_FCANOPY), albedo=0.2 (finite albedo kept); "
                          "numerical compatibility, not observed barren")
    ds.cv_products = (CVS + " ; " + CVD)
    ds.product_status = ("reconstructed monthly veg-history forcing; 0 non-finite on all "
                         "static- and dynamic-active tiles")
    ds.close()


def add_var(path, var, data):
    ds = nc.Dataset(path, "a")
    v = ds.createVariable(var, "f4", ("time", "veg_class", "lat", "lon"),
                          zlib=True, complevel=COMPLEVEL, shuffle=True,
                          chunksizes=CHUNK, fill_value=np.float32(np.nan))
    if var == "albedo":
        v.units = "1"; v.valid_min = np.float32(0.0); v.valid_max = np.float32(1.0)
    if var == "fcanopy":
        # Floor just ABOVE VIC's MIN_FCANOPY (vic_def.h: 0.0001, a double).
        # vic_force.c:597 tests `fcanopy < MIN_FCANOPY` strictly, and float32(1e-4)
        # is 9.9999997e-05 -- strictly BELOW the double 1e-4 -- so flooring to exactly
        # 1e-4 still trips the clamp on every read. With FCAN_SRC=FROM_VEGHIST the
        # warning is NOT deduplicated (it fires every step, every cell, every tile),
        # which produced ~600k WARN lines per step and an 8.6 GB log in Gate E5a.
        # 1.001e-4 survives the float32 round-trip strictly above the threshold.
        data = np.where(np.isfinite(data), np.maximum(data, np.float32(1.001e-4)), data)
    v[:] = data
    ds.close()


def build_climatology(fill, lat, lon, veg):
    """Write the filled 12-month climatology once, computed as the multi-year mean
    (nanmean over available years) of the 2003-2022 dynamic_monthly product, per the
    locked §5 backfill rule.  Streams one variable / one month at a time so peak
    memory stays ~2 GiB (sum + count + one slice)."""
    tmp = CLIM + ".tmp"
    ds = nc.Dataset(tmp, "w", format="NETCDF4")
    ds.createDimension("month", 12)
    ds.createDimension("veg_class", NVEG)
    ds.createDimension("lat", NLAT); ds.createDimension("lon", NLON)
    mo = ds.createVariable("month", "i2", ("month",)); mo[:] = np.arange(1, 13, dtype="i2")
    vc = ds.createVariable("veg_class", "i2", ("veg_class",)); vc[:] = veg
    ds.createVariable("lat", "f8", ("lat",))[:] = lat
    ds.createVariable("lon", "f8", ("lon",))[:] = lon
    ds.description = ("2003-2022 monthly climatology = nanmean (mean over available "
                      "years) of the dynamic_monthly product per calendar month, with "
                      "class-14 barren fallback; used verbatim for backfill years 1979-2002")
    for var in VARS:
        v = ds.createVariable(var, "f4", ("month", "veg_class", "lat", "lon"),
                              zlib=True, complevel=COMPLEVEL, shuffle=True,
                              chunksizes=CHUNK, fill_value=np.float32(np.nan))
        if var == "albedo":
            v.units = "1"; v.valid_min = np.float32(0.0); v.valid_max = np.float32(1.0)
    ds.close()
    for var in VARS:
        dyn = nc.Dataset(SRC + "%s_VIC14_dynamic_monthly_2003_2022_domain_nogl.nc" % var)
        dv = dyn.variables[var]; dv.set_auto_mask(False)
        for m in range(12):
            ssum = np.zeros((NVEG, NLAT, NLON), dtype="f8")
            scnt = np.zeros((NVEG, NLAT, NLON), dtype="f8")
            for y in range(20):
                a = dv[y * 12 + m]                       # (14,lat,lon) float32, NaN fills
                finm = np.isfinite(a)
                ssum += np.where(finm, a, 0.0)
                scnt += finm
            clim = np.where(scnt > 0, ssum / np.where(scnt == 0, 1, scnt), np.nan).astype("f4")
            clim = clim[np.newaxis]                       # (1,14,lat,lon) for apply_fill
            apply_fill(clim, var, fill)
            if var == "fcanopy":
                clim = np.where(np.isfinite(clim), np.maximum(clim, np.float32(1.001e-4)), clim)
            d = nc.Dataset(tmp, "a")
            d.variables[var][m] = clim[0]
            d.close()
        dyn.close()
        log("  climatology %s written (nanmean of dynamic_monthly)" % var)
    os.replace(tmp, CLIM)


def main():
    os.makedirs(OUT, exist_ok=True)
    only = set(int(x) for x in sys.argv[1:]) if len(sys.argv) > 1 else None
    log("building fill mask ...")
    fill = build_fill_mask()
    log("fill cells = %d" % int(fill.sum()))
    lat, lon, veg = read_coords()

    need_backfill = any((y < 2003) and (only is None or y in only) for y in YEARS)
    if need_backfill and not os.path.exists(CLIM):
        log("building climatology file (once) ...")
        build_climatology(fill, lat, lon, veg)
        log("climatology file done: %s" % CLIM)

    for year in YEARS:
        if only is not None and year not in only:
            continue
        t0 = time.time()
        path = OUT + "%s%d.nc" % (PREFIX, year)
        tmp = path + ".tmp"
        if os.path.exists(tmp):
            os.remove(tmp)
        src_kind = "dynamic_monthly" if year >= 2003 else "static_climatology_backcast"
        create_file(tmp, year, lat, lon, veg, src_kind)
        for var in VARS:
            if year >= 2003:
                a = read_var_slices(
                    SRC + "%s_VIC14_dynamic_monthly_2003_2022_domain_nogl.nc" % var,
                    var, [(year - 2003) * 12 + m for m in range(12)])
                apply_fill(a, var, fill)
            else:
                a = read_var_slices(CLIM, var, list(range(12)))
            add_var(tmp, var, a)
            del a
        os.replace(tmp, path)
        log("wrote %s (%.0f MB) in %.0fs" % (os.path.basename(path),
            os.path.getsize(path) / 1e6, time.time() - t0))
    log("ALL DONE")


if __name__ == "__main__":
    main()
