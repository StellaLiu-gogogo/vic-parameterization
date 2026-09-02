#!/usr/bin/env python3
"""Merge the dam records that share a grid cell, so every cell carries one dam.

Why this is needed
------------------
`03SaveCombination.py` splits the reservoir database by MODEL_AREA_FRAC into a
local stream (<1) and a global stream (>=1) and aggregates each onto the 5' grid
*independently*. A cell reached by both streams therefore ends up with two
records that share one `id` (the flat cell index). VIC cannot represent that:

  * `dam_set_ndamtypes` (dam_alloc_free.c:80-90) gives the cell nd_active = 2;
  * `dam_put_data` (dam_output.c:316, 333-393) writes `out_data[iCell][var][iDam]`
    while every plugin outvar is allocated with nelem = 1 (plugin_output.c:50,
    vic_history.c:50).

So the second dam's output is written one double past its allocation — undefined
behaviour — and its storage/inflow/release never appear in the output at all.
Gate H4 measured this directly: the 46 second-position local dams account
exactly for the 2,276.30 hm3 January reservoir-budget deficit
(HumanImpact_H4_DAMS验收_20260825.md §4).

Merge rule (documented choice)
------------------------------
For each cell holding two records, keep the larger-capacity one and fold the
other into it:

  capacity          = sum of the two
  type, year        = from the larger record (they are different reservoirs, and
                      the larger one carries the mechanism that dominates)
  inflow_fraction   = 1.0 if the kept record is global (global dams always take
                      the whole discharge in this product); otherwise the
                      capacity-weighted mean of the two
  service, service_fraction
                    = the kept record's map, with any cell it leaves unset taken
                      from the dropped record (the two maps are identical for
                      every pair in T1-T4, so in practice nothing is taken)
  Nservice          = recomputed as count(service > 0)

Both per-dam maps are ~99.9999% _FillValue -- the sampled slice has four real
cells -- and HDF5 stores no chunk that was never written, which is how a 460 GB
logical product fits in 6 MB. The writer therefore touches only the populated
bounding box of each slice; writing whole slices inflates the file ~230x.

Usage:
    merge_dual_dam_cells.py <src.nc> <dst.nc> <manifest.json>
"""
import json
import sys

import numpy as np
from netCDF4 import Dataset

def main(src_path, dst_path, manifest_path):
    src = Dataset(src_path)
    did = np.asarray(src.variables["id"][:])
    typ = np.asarray(src.variables["type"][:])
    year = np.asarray(src.variables["year"][:])
    cap = np.asarray(src.variables["capacity"][:], dtype=np.float64)
    ifr = np.asarray(src.variables["inflow_fraction"][:], dtype=np.float64)
    nsv = np.asarray(src.variables["Nservice"][:])
    ndam = did.size

    uniq, counts = np.unique(did, return_counts=True)
    dup_ids = uniq[counts > 1]
    if counts.max() > 2:
        raise SystemExit("more than two dams share a cell; the merge rule only "
                         "covers pairs")

    keep = np.ones(ndam, dtype=bool)
    merged_into = {}          # kept index -> dropped index
    manifest = []
    for cell in dup_ids:
        js = np.nonzero(did == cell)[0]
        a, b = (js[0], js[1]) if cap[js[0]] >= cap[js[1]] else (js[1], js[0])
        keep[b] = False
        merged_into[int(a)] = int(b)
        manifest.append({
            "cell_id": int(cell),
            "kept_index": int(a), "dropped_index": int(b),
            "kept_type": int(typ[a]), "dropped_type": int(typ[b]),
            "kept_capacity_hm3": float(cap[a]),
            "dropped_capacity_hm3": float(cap[b]),
            "kept_year": int(year[a]), "dropped_year": int(year[b]),
            "kept_inflow_fraction": float(ifr[a]),
            "dropped_inflow_fraction": float(ifr[b]),
        })

    sv, sf = src.variables["service"], src.variables["service_fraction"]
    identical_service = 0
    for a, b in merged_into.items():
        if np.array_equal(np.ma.filled(sv[a], -1), np.ma.filled(sv[b], -1)):
            identical_service += 1

    # merged 1-D fields, still on the source index space
    new_cap = cap.copy()
    new_ifr = ifr.copy()
    for a, b in merged_into.items():
        new_cap[a] = cap[a] + cap[b]
        if typ[a] == 1:
            new_ifr[a] = 1.0
        else:
            new_ifr[a] = (ifr[a] * cap[a] + ifr[b] * cap[b]) / (cap[a] + cap[b])

    kidx = np.nonzero(keep)[0]
    nkeep = kidx.size

    dst = Dataset(dst_path, "w", format="NETCDF4")
    dst.setncatts({k: src.getncattr(k) for k in src.ncattrs()})
    dst.history = (src.getncattr("history") + "\n" if "history" in src.ncattrs()
                   else "") + ("merge_dual_dam_cells.py: %d cells carried two "
                               "dam records; merged into one each" % len(dup_ids))
    for name, dim in src.dimensions.items():
        dst.createDimension(name, nkeep if name == "dam_class" else len(dim))

    def make(name):
        v = src.variables[name]
        chunks = v.chunking()
        if chunks == "contiguous":
            chunks = None
        else:
            # the source chunk along dam_class can exceed the shortened dimension
            chunks = [min(c, len(dst.dimensions[d]))
                      for c, d in zip(chunks, v.dimensions)]
        out = dst.createVariable(name, v.dtype, v.dimensions,
                                 zlib=True, complevel=4, shuffle=True,
                                 chunksizes=chunks,
                                 fill_value=v.getncattr("_FillValue")
                                 if "_FillValue" in v.ncattrs() else None)
        out.setncatts({k: v.getncattr(k) for k in v.ncattrs()
                       if k != "_FillValue"})
        return out

    for name in ("lat", "lon", "id_map"):
        make(name)[:] = src.variables[name][:]

    o_id, o_ty, o_yr = make("id"), make("type"), make("year")
    o_cap, o_ifr, o_ns = make("capacity"), make("inflow_fraction"), make("Nservice")
    o_sv, o_sf = make("service"), make("service_fraction")

    o_id[:] = did[kidx]
    o_ty[:] = typ[kidx]
    o_yr[:] = year[kidx]
    o_cap[:] = new_cap[kidx]
    o_ifr[:] = new_ifr[kidx]

    new_ns = np.empty(nkeep, dtype=nsv.dtype)
    for n, j in enumerate(kidx):
        if n % 500 == 0:
            print("  slice %d/%d" % (n, nkeep), flush=True)
        a_sv, a_sf = sv[j], sf[j]
        b = merged_into.get(int(j))
        if b is not None:
            o_sv_, o_sf_ = sv[b], sf[b]
            take = np.ma.getmaskarray(a_sv) & ~np.ma.getmaskarray(o_sv_)
            if take.any():
                a_sv = np.ma.where(take, o_sv_, a_sv)
                a_sf = np.ma.where(take, o_sf_, a_sf)
        live = ~np.ma.getmaskarray(a_sv)
        new_ns[n] = int((np.ma.filled(a_sv, -1) > 0).sum())
        if not live.any():
            continue
        # write only the populated bounding box; the rest of the slice stays
        # unwritten, so it reads back as _FillValue exactly as in the source and
        # HDF5 allocates no chunk for it
        r = np.nonzero(live.any(axis=1))[0]
        c = np.nonzero(live.any(axis=0))[0]
        r0, r1, c0, c1 = r[0], r[-1] + 1, c[0], c[-1] + 1
        o_sv[n, r0:r1, c0:c1] = a_sv[r0:r1, c0:c1]
        o_sf[n, r0:r1, c0:c1] = a_sf[r0:r1, c0:c1]
    o_ns[:] = new_ns

    dst.close()
    src.close()

    summary = {
        "source": src_path, "output": dst_path,
        "dams_in": int(ndam), "dams_out": int(nkeep),
        "dual_cells_merged": int(len(dup_ids)),
        "pairs_with_identical_service_map": int(identical_service),
        "capacity_in_hm3": float(cap.sum()),
        "capacity_out_hm3": float(new_cap[kidx].sum()),
        "kept_type_global": int((typ[kidx][np.isin(kidx, list(merged_into))] == 1).sum()),
        "kept_type_local": int((typ[kidx][np.isin(kidx, list(merged_into))] == 0).sum()),
        "merges": manifest,
    }
    with open(manifest_path, "w") as fh:
        json.dump(summary, fh, indent=1)
    print(json.dumps({k: v for k, v in summary.items() if k != "merges"}, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:4])
