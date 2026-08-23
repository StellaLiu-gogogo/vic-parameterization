#!/usr/bin/env python
"""Feasibility check for a strict-§5 backfill = nanmean(2003-2022 dynamic_monthly):
does nanmean cover every static-active tile?  A static-active tile that is NaN in
all 20 dynamic years would be left non-finite by nanmean (barren fallback only
rescues class 14).  Reports, per variable and per month, the count of such tiles
by class, restricted to static Cv>0 tiles.
"""
import numpy as np, netCDF4 as nc, warnings, sys
warnings.filterwarnings("ignore")
BASE = "/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/outputs/vegetation/final_vic14/"
CVS = "/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/outputs/natural/cv/MCD12Q1_LC_Type2_Cv_VIC14_static_2003_2022_domain_nogl_cv_gt_0p001_barren_fallback_v1.nc"
FILL = "/tmp/claude-17595343/-lustre-nobackup-WUR-ESG-liu297-vic-coupled/62bac1cb-c9b1-448d-ba42-22da401f6a00/scratchpad/fill_cells.npy"

cs = nc.Dataset(CVS); Cvs = np.ma.filled(cs.variables["Cv"][:], np.nan); cs.close()
static_act = np.isfinite(Cvs) & (Cvs > 0)          # (14,lat,lon)
fill = np.load(FILL)                                # class-14 barren-fill cells (lat,lon)

for var in (sys.argv[1:] or ["albedo", "lai", "fcanopy"]):
    dyn = nc.Dataset(BASE + "%s_VIC14_dynamic_monthly_2003_2022_domain_nogl.nc" % var)
    dv = dyn.variables[var]; dv.set_auto_mask(False)
    worst = np.zeros(14, dtype=np.int64)
    tot_uncovered = 0
    for m in range(12):
        anyfin = np.zeros((14, 1680, 4320), dtype=bool)
        for y in range(20):
            anyfin |= np.isfinite(dv[y * 12 + m])
        # static-active but never finite in 20 years  -> nanmean would be NaN
        bad = static_act & ~anyfin
        # class-14 barren-fill cells are rescued by the fallback
        bad13 = bad[13] & ~fill
        bad = bad.copy(); bad[13] = bad13
        pc = bad.reshape(14, -1).sum(1)
        worst = np.maximum(worst, pc)
        tot_uncovered += int(bad.sum())
    dyn.close()
    print("== %s == static-active tiles NaN in ALL 20 yrs (after class14 barren-fill):" % var,
          flush=True)
    print("   per-class worst-month count:", worst.tolist(), flush=True)
    print("   total (summed over 12 months):", tot_uncovered, flush=True)
print("DONE", flush=True)
