#!/usr/bin/env python3
"""QA the merged dam parameter file against its source.

Contract (from HumanImpact_Dam参数分级重建_20260819.md plus what H4 exposed):
  1. every cell carries at most one dam                       <- the point of v2
  2. `id_map` is untouched, and every `id` resolves to a cell
  3. type in {0,1}, year in [0,65535], capacity > 0,
     inflow_fraction in (0,1], Nservice >= 1 and == count(service > 0)
  4. total capacity is preserved (merge sums, it does not drop)
  5. every record not involved in a merge is byte-for-byte the source record,
     including its service and service_fraction maps
  6. merged records: capacity is the sum, service is the union

Usage: qa_dam_params_v2.py <src.nc> <v2.nc> <manifest.json>
"""
import json
import sys

import numpy as np
from netCDF4 import Dataset

def main(src_path, v2_path, manifest_path):
    man = json.load(open(manifest_path))
    merges = {m["kept_index"]: m for m in man["merges"]}
    dropped = {m["dropped_index"] for m in man["merges"]}

    s, v = Dataset(src_path), Dataset(v2_path)
    fail = []

    def chk(name, ok, detail=""):
        print("%-58s %s %s" % (name, "PASS" if ok else "FAIL", detail))
        if not ok:
            fail.append(name)

    sid, vid = np.asarray(s.variables["id"][:]), np.asarray(v.variables["id"][:])
    scap = np.asarray(s.variables["capacity"][:], float)
    vcap = np.asarray(v.variables["capacity"][:], float)
    vtyp = np.asarray(v.variables["type"][:])
    vyr = np.asarray(v.variables["year"][:])
    vifr = np.asarray(v.variables["inflow_fraction"][:], float)
    vns = np.asarray(v.variables["Nservice"][:])

    keep_idx = np.array([j for j in range(sid.size) if j not in dropped])
    chk("record count = source - merges",
        vid.size == sid.size - len(man["merges"]),
        "%d vs %d" % (vid.size, sid.size))
    chk("1. every cell carries at most one dam",
        np.unique(vid).size == vid.size)
    chk("2. id_map identical to source",
        np.array_equal(np.asarray(s.variables["id_map"][:]),
                       np.asarray(v.variables["id_map"][:])))
    idm = np.asarray(v.variables["id_map"][:]).ravel()
    chk("2. every id resolves to a grid cell", bool(np.all(np.isin(vid, idm))))
    chk("3. type in {0,1}", bool(np.all(np.isin(vtyp, [0, 1]))))
    chk("3. year in [0,65535]", bool(vyr.min() >= 0 and vyr.max() <= 65535))
    chk("3. capacity > 0", bool(vcap.min() > 0), "min %.3f" % vcap.min())
    chk("3. inflow_fraction in (0,1]",
        bool(vifr.min() > 0 and vifr.max() <= 1),
        "min %.4f max %.4f" % (vifr.min(), vifr.max()))
    chk("3. Nservice >= 1", bool(vns.min() >= 1))
    chk("4. total capacity preserved",
        abs(vcap.sum() - scap.sum()) < 1e-6 * scap.sum(),
        "%.1f vs %.1f hm3" % (vcap.sum(), scap.sum()))
    chk("4. id order preserved for kept records",
        np.array_equal(vid, sid[keep_idx]))

    ssv, ssf = s.variables["service"], s.variables["service_fraction"]
    vsv, vsf = v.variables["service"], v.variables["service_fraction"]
    unchanged_ok = True
    merged_ok = True
    ns_ok = True
    for n, j in enumerate(keep_idx):
        b_sv = np.ma.filled(vsv[n], -1)
        if (b_sv > 0).sum() != vns[n]:
            ns_ok = False
        a_sv = np.ma.filled(ssv[j], -1)
        if int(j) in merges:
            d = merges[int(j)]["dropped_index"]
            union = np.where(a_sv > -1, a_sv, np.ma.filled(ssv[d], -1))
            if not np.array_equal(b_sv, union):
                merged_ok = False
        else:
            if not (np.array_equal(a_sv, b_sv) and
                    np.array_equal(np.ma.filled(ssf[j], np.inf),
                                   np.ma.filled(vsf[n], np.inf))):
                unchanged_ok = False
    chk("3. Nservice == count(service > 0)", ns_ok)
    chk("5. untouched records identical incl. service maps", unchanged_ok)
    chk("6. merged records carry the union service map", merged_ok)

    cap_ok = all(abs(vcap[np.nonzero(keep_idx == k)[0][0]] -
                     (m["kept_capacity_hm3"] + m["dropped_capacity_hm3"])) < 1e-9
                 for k, m in merges.items())
    chk("6. merged capacity is the sum of the pair", cap_ok)

    s.close()
    v.close()
    print("\n%s  (%d checks failed)" % ("QA PASS" if not fail else "QA FAIL",
                                        len(fail)))
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:4]))
