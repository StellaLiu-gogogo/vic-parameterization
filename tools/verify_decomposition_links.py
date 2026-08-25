#!/usr/bin/env python3
"""Independent re-scan of the new decomposition: read it back from disk and
count cross-group links of both kinds, plus routing-basin atomicity."""
import json
import numpy as np
from netCDF4 import Dataset

P = "/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter"
NEW = P + "/outputs/decomposition/v1.1.0_20260825/vic_global_5min_file_decomposition_wateruse_dams_v1.1.0_20260825.nc"
OLD = P + "/outputs/water_use/receiving_network/v1.0.0_20260817/vic_global_5min_file_decomposition_wateruse_v1.0.0_20260817.nc"
WU = P + "/work/water_use/receiving/vic_global_5min_wateruse_receiving_global_candidate.nc"
DAM = P + "/outputs/human_impact/dam_parameter_candidate_v1/T3_extended/dam_params_5min_T3_extended.nc"

g = {}
for lab, f in (("new", NEW), ("old", OLD)):
    with Dataset(f) as d:
        g[lab] = d.variables["basin"][:].filled(-1).ravel()
with Dataset(NEW) as d:
    rb = d.variables["routing_basin"][:].filled(-1).ravel()

rep = {}
# --- link checks ---
with Dataset(WU) as d:
    rid = d.variables["receiving_id"][:].filled(-1).ravel()
    ns = d.dimensions["wu_receiving"].size
    rec = d.variables["receiving"][:].filled(0).reshape(ns, -1)
mx = int(rid.max()); lut = np.full(mx + 2, -1, dtype=np.int64)
v = rid > 0; lut[rid[v]] = np.nonzero(v)[0]
tot = {"wu": 0, "dam": 0}
cross = {"new_wu": 0, "old_wu": 0, "new_dam": 0, "old_dam": 0}
for k in range(ns):
    s = rec[k]; m = s > 0
    di = np.nonzero(m)[0]; ids = s[m]
    ok = (ids <= mx) & (lut[np.minimum(ids, mx)] >= 0)
    a, b = di[ok], lut[ids[ok]]
    tot["wu"] += a.size
    cross["new_wu"] += int((g["new"][a] != g["new"][b]).sum())
    cross["old_wu"] += int((g["old"][a] != g["old"][b]).sum())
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
        a, b = idx[ok], dl[ids[ok]]
        tot["dam"] += a.size
        cross["new_dam"] += int((g["new"][a] != g["new"][b]).sum())
        cross["old_dam"] += int((g["old"][a] != g["old"][b]).sum())
rep["links"] = {"wateruse_total": tot["wu"], "dam_total": tot["dam"],
                "cross_group_NEW_wateruse": cross["new_wu"],
                "cross_group_NEW_dam": cross["new_dam"],
                "cross_group_OLD_wateruse": cross["old_wu"],
                "cross_group_OLD_dam": cross["old_dam"]}

# --- routing basin atomicity (routing FILE requirement) ---
a = (rb >= 0) & (g["new"] >= 0)
pairs = np.unique(np.stack([rb[a], g["new"][a]], axis=1), axis=0)
b, c = np.unique(pairs[:, 0], return_counts=True)
rep["routing_basin_atomicity"] = {"basins": int(b.size),
                                  "split_across_groups": int((c > 1).sum())}
# --- mask identity with the old file ---
rep["mask"] = {"new_active": int((g["new"] >= 0).sum()),
               "old_active": int((g["old"] >= 0).sum()),
               "mismatch": int(((g["new"] >= 0) != (g["old"] >= 0)).sum())}
# --- balance ---
gid, gsz = np.unique(g["new"][g["new"] >= 0], return_counts=True)
rep["balance"] = {"n_groups": int(gid.size), "largest": int(gsz.max()),
                  "smallest": int(gsz.min()),
                  "max_usable_ntasks": round(float(gsz.sum()) / gsz.max(), 2)}
print(json.dumps(rep, indent=1))
