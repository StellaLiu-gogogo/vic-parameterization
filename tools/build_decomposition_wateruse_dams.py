#!/usr/bin/env python3
"""Decomposition v1.1: same merge cap as v1.0.0_20260817 (69,678 = the largest
single routing basin, so parallelism is unchanged at ~31.4 ranks), but

  1. it merges on BOTH water-use remote-withdrawal links and dam service links
     (v1 saw only water-use links, which is why 2,462 dam links cross groups);
  2. it orders candidate merges smallest-union-first instead of arbitrarily,
     which honours far more links for exactly the same cap;
  3. every link it cannot honour is written to a manifest, so the loss is
     recorded rather than silent.

Why a cap at all: a FILE decomposition hands whole groups to ranks and a
component cannot be split, so the largest component sets the wall clock
(max_usable_ntasks = active_cells / largest_component). Removing the cap
honours every link but grows the largest component to 372,255 cells and drops
usable ranks from 31.4 to 5.9 -- a 5.3x wall-clock penalty. The owner chose to
keep the cap and record the loss.

Usage: build_decomp_v11.py <out.nc> <manifest.json> [ngroups] [priority]
       priority: "uniform" (default) or "dams_first"
"""
import json
import sys
import numpy as np
from netCDF4 import Dataset

P = "/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter"
WU = P + "/work/water_use/receiving/vic_global_5min_wateruse_receiving_global_candidate.nc"
DAM = P + "/outputs/human_impact/dam_parameter_candidate_v1/T3_extended/dam_params_5min_T3_extended.nc"
SRC = P + "/outputs/decomposition/v1.0.0_20260808/vic_global_5min_file_decomposition_routing_v1.0.0_20260804_groups256_v1.0.0_20260808.nc"

OUT = sys.argv[1]
MANIFEST = sys.argv[2]
NGROUPS = int(sys.argv[3]) if len(sys.argv) > 3 else 128
PRIORITY = sys.argv[4] if len(sys.argv) > 4 else "uniform"
CAP = 69678

with Dataset(SRC) as d:
    lat = np.asarray(d.variables["lat"][:])
    lon = np.asarray(d.variables["lon"][:])
    rb2d = d.variables["routing_basin"][:].filled(-1)
shape = rb2d.shape
nlon = shape[1]
rb = rb2d.ravel()
act = rb >= 0
ncell = int(act.sum())
bids, bsz = np.unique(rb[act], return_counts=True)
bindex = np.full(int(bids.max()) + 2, -1, dtype=np.int64)
bindex[bids] = np.arange(bids.size)

# ---- collect every link as (cellA, cellB, kind) ----------------------------
A, B, K = [], [], []


def collect(a, b, kind):
    A.append(a); B.append(b); K.append(np.full(a.size, kind, dtype=np.int8))


with Dataset(WU) as d:
    rid = d.variables["receiving_id"][:].filled(-1).ravel()
    ns = d.dimensions["wu_receiving"].size
    rec = d.variables["receiving"][:].filled(0).reshape(ns, -1)
mx = int(rid.max()); lut = np.full(mx + 2, -1, dtype=np.int64)
v = rid > 0; lut[rid[v]] = np.nonzero(v)[0]
for k in range(ns):
    s = rec[k]; m = s > 0
    di = np.nonzero(m)[0]; ids = s[m]
    ok = (ids <= mx) & (lut[np.minimum(ids, mx)] >= 0)
    collect(di[ok], lut[ids[ok]], 0)

with Dataset(DAM) as d:
    idm = d.variables["id_map"][:].filled(-1).ravel()
    nd = d.dimensions["dam_class"].size
    svc = d.variables["service"]
    dmx = int(idm.max()); dl = np.full(dmx + 2, -1, dtype=np.int64)
    v2 = idm > 0; dl[idm[v2]] = np.nonzero(v2)[0]
    for j in range(nd):
        s = np.asarray(svc[j]).ravel()
        idx = np.nonzero(s > 0)[0]
        if idx.size == 0:
            continue
        ids = s[idx]
        ok = (ids <= dmx) & (dl[np.minimum(ids, dmx)] >= 0)
        collect(idx[ok], dl[ids[ok]], 1)

cellA = np.concatenate(A); cellB = np.concatenate(B); kind = np.concatenate(K)
n_wu = int((kind == 0).sum()); n_dam = int((kind == 1).sum())
basA = bindex[rb[cellA]]; basB = bindex[rb[cellB]]
crossing = basA != basB

# ---- merge with cap, smallest-union-first ---------------------------------
parent = np.arange(bids.size, dtype=np.int64)
size = bsz.astype(np.int64).copy()


def find(x):
    while parent[x] != x:
        parent[x] = parent[parent[x]]
        x = parent[x]
    return x


idx_cross = np.nonzero(crossing)[0]
key = (bsz[basA[idx_cross]] + bsz[basB[idx_cross]]).astype(np.int64)
if PRIORITY == "dams_first":
    # dam links get a large negative offset so they are considered first
    key = key + np.where(kind[idx_cross] == 1, -10**12, 0)
order = idx_cross[np.argsort(key, kind="stable")]

dropped = []
for e in order:
    ra, rb_ = find(int(basA[e])), find(int(basB[e]))
    if ra == rb_:
        continue
    if size[ra] + size[rb_] > CAP:
        dropped.append(e)
        continue
    parent[rb_] = ra
    size[ra] += size[rb_]

# ---- pack components into groups (greedy LPT, matching VIC's own rule) ----
roots = np.array([find(i) for i in range(bids.size)])
uroots, inv = np.unique(roots, return_inverse=True)
comp_size = np.zeros(uroots.size, dtype=np.int64)
np.add.at(comp_size, inv, bsz)
load = np.zeros(NGROUPS, dtype=np.int64)
comp_group = np.empty(uroots.size, dtype=np.int64)
for ci in np.argsort(-comp_size):
    gi = int(np.argmin(load))
    comp_group[ci] = gi
    load[gi] += comp_size[ci]
basin_group = comp_group[inv]
gcell = np.full(rb.size, -1, dtype=np.int32)
gcell[act] = basin_group[bindex[rb[act]]].astype(np.int32)

# ---- verify the drop list against the final grouping ----------------------
dropped = np.array(dropped, dtype=np.int64)
still_cross = gcell[cellA] != gcell[cellB]
lost_wu = int((still_cross & (kind == 0)).sum())
lost_dam = int((still_cross & (kind == 1)).sum())

summary = {
    "merge_cap": CAP,
    "priority": PRIORITY,
    "routing_basins": int(bids.size),
    "links_total": int(cellA.size),
    "wateruse_links": n_wu,
    "dam_service_links": n_dam,
    "cross_basin_links": int(crossing.sum()),
    "wateruse_links_lost": lost_wu,
    "dam_links_lost": lost_dam,
    "wateruse_lost_pct": round(100.0 * lost_wu / n_wu, 4),
    "dam_lost_pct": round(100.0 * lost_dam / n_dam, 4),
    "merged_components": int(uroots.size),
    "largest_component": int(comp_size.max()),
    "n_groups": NGROUPS,
    "largest_group": int(load.max()),
    "smallest_group": int(load.min()),
    "total_active": int(load.sum()),
    "max_usable_ntasks": round(ncell / float(load.max()), 2),
}
print(json.dumps(summary, indent=1))

# ---- write the decomposition ---------------------------------------------
with Dataset(OUT, "w", format="NETCDF4") as o:
    o.createDimension("lat", shape[0]); o.createDimension("lon", shape[1])
    o.createVariable("lat", "f8", ("lat",))[:] = lat
    o.variables["lat"].units = "degrees_north"
    o.createVariable("lon", "f8", ("lon",))[:] = lon
    o.variables["lon"].units = "degrees_east"
    vb = o.createVariable("basin", "i4", ("lat", "lon"), zlib=True,
                          complevel=4, fill_value=np.int32(-1))
    vb[:] = gcell.reshape(shape)
    vb.units = "1"
    vb.long_name = "VIC FILE decomposition group ID (water-use and dam aware)"
    vb.description = (
        "Routing basins merged where a water-use remote-withdrawal link or a "
        "dam service link crosses them, subject to a component size cap equal "
        "to the largest single routing basin, then packed into groups by "
        "greedy largest-processing-time. Merges are attempted "
        "smallest-union-first. Links that could not be honoured under the cap "
        "are listed in the companion manifest -- they are lost at run time and "
        "VIC reports that only as a log_warn.")
    vr = o.createVariable("routing_basin", "i4", ("lat", "lon"), zlib=True,
                          complevel=4, fill_value=np.int32(-1))
    vr[:] = rb2d.astype(np.int32)
    vr.units = "1"
    vr.long_name = "Routing basin ID defined by terminal cell"
    o.title = ("VIC global 5 arc-minute decomposition aware of both water-use "
               "and dam service links (capped)")
    o.Conventions = "CF-1.8"
    o.source_routing_basins = SRC
    o.source_wateruse_links = WU
    o.source_dam_links = DAM
    o.dropped_links_manifest = MANIFEST
    o.summary = json.dumps(summary)

# ---- write the manifest of lost links -------------------------------------
li = np.nonzero(still_cross)[0]
recs = []
for e in li:
    a, b = int(cellA[e]), int(cellB[e])
    recs.append({
        "kind": "wateruse" if kind[e] == 0 else "dam",
        "demander_flat_idx": a,
        "demander_lat": round(float(lat[a // nlon]), 4),
        "demander_lon": round(float(lon[a % nlon]), 4),
        "supplier_flat_idx": b,
        "supplier_lat": round(float(lat[b // nlon]), 4),
        "supplier_lon": round(float(lon[b % nlon]), 4),
        "demander_routing_basin": int(rb[a]),
        "supplier_routing_basin": int(rb[b]),
        "demander_group": int(gcell[a]),
        "supplier_group": int(gcell[b]),
    })
with open(MANIFEST, "w") as fh:
    json.dump({"summary": summary,
               "note": ("Each record is a link whose two endpoints ended up in "
                        "different decomposition groups and will therefore be "
                        "dropped by VIC at run time (wu_init.c:171-176 / "
                        "dam_init.c:171-176, log_warn only). For water use the "
                        "demander loses access to that remote source; for dams "
                        "the servicing cell stops being served by that "
                        "reservoir."),
               "lost_links": recs}, fh, indent=1)
print(f"manifest: {len(recs)} lost links -> {MANIFEST}")
