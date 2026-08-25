#!/usr/bin/env python3
"""Trade-off curve: merge cap vs links dropped vs usable parallelism.

Merging basins connected by water-use or dam links with a size cap: a link is
honoured if merging its two components keeps the result within the cap,
otherwise the link is dropped (that connection silently stops working at
runtime). No cap = zero loss but the largest component pins wall clock.

Links are processed smallest-union-first so that cheap merges happen before
expensive ones -- that keeps more links for a given cap than arbitrary order.
"""
import json
import numpy as np
from netCDF4 import Dataset

P = "/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter"
WU = P + "/work/water_use/receiving/vic_global_5min_wateruse_receiving_global_candidate.nc"
DAM = P + "/outputs/human_impact/dam_parameter_candidate_v1/T3_extended/dam_params_5min_T3_extended.nc"
DEC = P + "/outputs/decomposition/v1.0.0_20260808/vic_global_5min_file_decomposition_routing_v1.0.0_20260804_groups256_v1.0.0_20260808.nc"

with Dataset(DEC) as d:
    rb = d.variables["routing_basin"][:].filled(-1).ravel()
act = rb >= 0
ncell = int(act.sum())
bids, bsz = np.unique(rb[act], return_counts=True)
bindex = np.full(int(bids.max()) + 2, -1, dtype=np.int64)
bindex[bids] = np.arange(bids.size)

edges = []          # (basin_a, basin_b, kind)  kind 0 = wateruse, 1 = dam


def add(a_cells, b_cells, kind):
    ba, bb = bindex[rb[a_cells]], bindex[rb[b_cells]]
    diff = ba != bb
    for x, y in zip(ba[diff], bb[diff]):
        edges.append((int(x), int(y), kind))


with Dataset(WU) as d:
    rid = d.variables["receiving_id"][:].filled(-1).ravel()
    nslot = d.dimensions["wu_receiving"].size
    rec = d.variables["receiving"][:].filled(0).reshape(nslot, -1)
mx = int(rid.max())
lut = np.full(mx + 2, -1, dtype=np.int64)
v = rid > 0
lut[rid[v]] = np.nonzero(v)[0]
n_wu = 0
for k in range(nslot):
    s = rec[k]
    m = s > 0
    n_wu += int(m.sum())
    di = np.nonzero(m)[0]
    ids = s[m]
    ok = (ids <= mx) & (lut[np.minimum(ids, mx)] >= 0)
    add(di[ok], lut[ids[ok]], 0)

with Dataset(DAM) as d:
    id_map = d.variables["id_map"][:].filled(-1).ravel()
    ndam = d.dimensions["dam_class"].size
    svc = d.variables["service"]
    dmx = int(id_map.max())
    dlut = np.full(dmx + 2, -1, dtype=np.int64)
    v2 = id_map > 0
    dlut[id_map[v2]] = np.nonzero(v2)[0]
    n_dam = 0
    for j in range(ndam):
        s = np.asarray(svc[j]).ravel()
        idx = np.nonzero(s > 0)[0]
        if idx.size == 0:
            continue
        ids = s[idx]
        ok = (ids <= dmx) & (dlut[np.minimum(ids, dmx)] >= 0)
        n_dam += int(ok.sum())
        add(idx[ok], dlut[ids[ok]], 1)

E = np.array(edges, dtype=np.int64)
n_cross_wu = int((E[:, 2] == 0).sum())
n_cross_dam = int((E[:, 2] == 1).sum())


def run(cap):
    parent = np.arange(bids.size, dtype=np.int64)
    size = bsz.astype(np.int64).copy()

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    # smallest-union-first: repeatedly take the cheapest feasible merge
    order = np.argsort([bsz[a] + bsz[b] for a, b, _ in edges])
    dropped = [0, 0]
    for e in order:
        a, b, kind = E[e]
        ra, rb_ = find(a), find(b)
        if ra == rb_:
            continue
        if size[ra] + size[rb_] > cap:
            dropped[kind] += 1
            continue
        parent[rb_] = ra
        size[ra] += size[rb_]
    # second pass: links skipped early may now be feasible? keep it simple and
    # honest -- report the single-pass result.
    roots = np.array([find(i) for i in range(bids.size)])
    comp = np.zeros(bids.size, dtype=np.int64)
    np.add.at(comp, roots, bsz)
    s = comp[comp > 0]
    return {
        "cap": int(cap),
        "largest_component": int(s.max()),
        "components": int(s.size),
        "wu_links_dropped": dropped[0],
        "dam_links_dropped": dropped[1],
        "wu_dropped_pct": round(100.0 * dropped[0] / n_wu, 3),
        "dam_dropped_pct": round(100.0 * dropped[1] / n_dam, 3),
        "max_usable_ntasks": round(ncell / float(s.max()), 2),
        "relative_walltime_vs_cap69678": None,
    }


base = None
rows = []
for cap in (69678, 100000, 150000, 200000, 300000, 400000, 10**9):
    r = run(cap)
    rows.append(r)
    print(json.dumps(r))
big = rows[0]["largest_component"]
for r in rows:
    r["relative_walltime_vs_cap69678"] = round(r["largest_component"] / big, 2)

out = {"active_cells": ncell, "wateruse_links": n_wu, "dam_links": n_dam,
       "cross_basin_wu": n_cross_wu, "cross_basin_dam": n_cross_dam,
       "rows": rows}
print()
print(json.dumps(out, indent=1))
with open(__file__.replace(".py", "_report.json"), "w") as fh:
    json.dump(out, fh, indent=1)
