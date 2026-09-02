#!/usr/bin/env python3
"""Add a default dam state to a VIC state file written without the dam plugin.

Why this exists
---------------
`plugin_restore()` calls `dam_restore()` whenever DAMS is on
(plugin_setup.c:260), and `dam_restore()` looks every dam state variable up with
`nc_inq_varid` guarded by `check_nc_status` (dam_state.c:373-376). A state file
written with DAMS off has none of them, so a DAMS-on run cannot restart from it
-- it dies during initialisation.

The H-line spin-up runs as a natural configuration (no dam plugin), so its end
state has to be seeded before the one-year DAMS transition segment can restart
from it. The seeded values are exactly what `dam_generate_default_state()`
(dam_populate.c:45-49) and `initialize_dam_var()` (dam_init_library.c:34-61)
would produce on a cold start:

    storage        = capacity * DAM_ALPHA        (0.85, plugin_init_library.c:112)
    op_month       = NODATA_DAM = -1
    active         = 0 (false)
    everything else (totals, register_steps, months_running, the three history
    arrays, op_release, op_storage) = 0

Indexing: `dam_restore` reads a flat buffer of length NDAMTYPES and assigns
through `dam_con_map[i].didx[j]`, where j runs over the dam records in
parameter-file order. So element j here must be dam record j of DAMS_PARAMETERS.

Usage:
    seed_dam_state.py <state_in.nc> <state_out.nc> <dam_params.nc>
"""
import shutil
import sys

import numpy as np
from netCDF4 import Dataset

DAM_ALPHA = 0.85
DAM_HIST_YEARS = 5
MONTHS_PER_YEAR = 12
NODATA_DAM = -1

SCALARS = ["STATE_DAM_ACTIVE", "STATE_DAM_OP_MONTH", "STATE_DAM_STORAGE",
           "STATE_DAM_TOTAL_INFLOW", "STATE_DAM_TOTAL_DEMAND",
           "STATE_DAM_TOTAL_EFR", "STATE_DAM_REGISTER_STEPS",
           "STATE_DAM_MONTHS_RUNNING"]
HISTS = ["STATE_DAM_HISTORY_INFLOW", "STATE_DAM_HISTORY_DEMAND",
         "STATE_DAM_HISTORY_EFR"]
MONTHLY = ["STATE_DAM_OP_RELEASE", "STATE_DAM_OP_STORAGE"]


def main(src, dst, dam_params):
    p = Dataset(dam_params)
    cap = np.asarray(p.variables["capacity"][:], dtype=np.float64)
    dam_id = np.asarray(p.variables["id"][:])
    p.close()
    ndam = cap.size
    if np.unique(dam_id).size != ndam:
        raise SystemExit("dam parameters hold more than one dam per cell; "
                         "seed against the merged v2 product instead")

    print("copying %s -> %s" % (src, dst))
    shutil.copyfile(src, dst)

    d = Dataset(dst, "a")
    for name, size in (("dam_class", ndam),
                       ("dam_hist", MONTHS_PER_YEAR * DAM_HIST_YEARS),
                       ("dam_month", MONTHS_PER_YEAR)):
        if name in d.dimensions:
            if len(d.dimensions[name]) != size:
                raise SystemExit("%s already present with size %d, expected %d"
                                 % (name, len(d.dimensions[name]), size))
        else:
            d.createDimension(name, size)

    existing = [n for n in SCALARS + HISTS + MONTHLY if n in d.variables]
    if existing:
        raise SystemExit("state already carries dam variables: %s" % existing)

    def mk(name, dims):
        v = d.createVariable(name, "f8", dims, zlib=True, complevel=2)
        v.long_name = name.replace("STATE_DAM_", "dam_").lower()
        v.description = ("seeded by seed_dam_state.py: cold-start default, "
                         "no dam history")
        return v

    for n in SCALARS:
        v = mk(n, ("dam_class",))
        if n == "STATE_DAM_STORAGE":
            v[:] = cap * DAM_ALPHA
        elif n == "STATE_DAM_OP_MONTH":
            v[:] = np.full(ndam, float(NODATA_DAM))
        else:
            v[:] = np.zeros(ndam)
    for n in HISTS:
        mk(n, ("dam_class", "dam_hist"))[:] = np.zeros(
            (ndam, MONTHS_PER_YEAR * DAM_HIST_YEARS))
    for n in MONTHLY:
        mk(n, ("dam_class", "dam_month"))[:] = np.zeros(
            (ndam, MONTHS_PER_YEAR))

    d.dam_state_seeded = ("cold-start dam state added by seed_dam_state.py "
                          "from %s; storage = capacity * %.2f, no history"
                          % (dam_params.split("/")[-1], DAM_ALPHA))
    d.close()

    v = Dataset(dst)
    st = np.asarray(v.variables["STATE_DAM_STORAGE"][:])
    om = np.asarray(v.variables["STATE_DAM_OP_MONTH"][:])
    mr = np.asarray(v.variables["STATE_DAM_MONTHS_RUNNING"][:])
    v.close()
    print("dams              : %d" % ndam)
    print("storage total     : %.1f hm3 (= %.2f x capacity %.1f)"
          % (st.sum(), DAM_ALPHA, cap.sum()))
    print("storage matches   : %s"
          % bool(np.allclose(st, cap * DAM_ALPHA, rtol=0, atol=1e-9)))
    print("op_month all -1   : %s" % bool(np.all(om == -1)))
    print("months_running 0  : %s" % bool(np.all(mr == 0)))


if __name__ == "__main__":
    main(*sys.argv[1:4])
