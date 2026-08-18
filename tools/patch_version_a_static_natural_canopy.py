#!/usr/bin/env python3
"""Patch natural future-union cold-start canopy gaps in B4 static component."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path

import netCDF4
import numpy as np
from scipy.spatial import cKDTree

from vic_parameter.human_impact.crop_canopy import EARTH_RADIUS_KM, _distance_km, _xyz


FIELDS = ("LAI", "fcanopy", "albedo")
NATURAL_HUMAN_CLASSES = tuple(range(11)) + (12, 15)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--b3-barren", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--neighbor-limit-km", type=float, default=500.0)
    parser.add_argument("--latitude-band-degrees", type=float, default=5.0)
    args = parser.parse_args()
    if args.output.exists() or args.manifest.exists():
        raise FileExistsError("refusing to overwrite B4 v4 patch output")
    args.output.parent.mkdir(parents=True, exist_ok=True); args.manifest.parent.mkdir(parents=True, exist_ok=True)
    partial = args.output.with_suffix(args.output.suffix + ".partial")
    if partial.exists():
        raise FileExistsError(f"stale partial exists: {partial}")
    shutil.copy2(args.source, partial)
    summaries = []
    try:
        with netCDF4.Dataset(partial, "r+") as dataset, netCDF4.Dataset(args.b3_barren) as b3:
            lat=np.asarray(dataset["lat"][:],dtype="f8"); lon=np.asarray(dataset["lon"][:],dtype="f8")
            bits=np.asarray(dataset["class_union_bits"][:],dtype="u2")
            lon2d,lat2d=np.meshgrid(lon,lat)
            band_index=np.floor((lat+90.0)/args.latitude_band_degrees).astype(int)
            for human in NATURAL_HUMAN_CLASSES:
                target=(bits & np.uint16(1<<human)) != 0
                base=np.ma.asarray(dataset["LAI"][human,0]).astype("f4").filled(np.nan)
                donor=np.isfinite(base)
                missing=target & ~donor
                if not missing.any():
                    summaries.append({"class_id":human+1,"missing_cells":0})
                    continue

                b3_mask=np.zeros(target.shape,dtype=bool)
                if human == 15:
                    b3_values=np.ma.asarray(b3["LAI_climatology"][0]).astype("f4").filled(np.nan)
                    b3_mask=missing & np.isfinite(b3_values)
                spatial_missing=missing & ~b3_mask
                donor_flat=np.flatnonzero(donor); missing_flat=np.flatnonzero(spatial_missing)
                nearest_source=np.full(target.size,-1,dtype="i8")
                nearest_km=np.full(target.size,np.nan,dtype="f4")
                if missing_flat.size:
                    chord,index=cKDTree(_xyz(lon2d[donor],lat2d[donor])).query(_xyz(lon2d[spatial_missing],lat2d[spatial_missing]),workers=-1)
                    km=_distance_km(chord); accepted=km<=args.neighbor_limit_km
                    nearest_source[missing_flat[accepted]]=donor_flat[index[accepted]]
                    nearest_km[missing_flat]=km.astype("f4")

                counts={"b3_numerical_barren":int(b3_mask.sum()),"nearest_500km":0,"latitude_band":0,"global":0}
                for field in FIELDS:
                    for month in range(12):
                        values=np.ma.asarray(dataset[field][human,month]).astype("f4").filled(np.nan)
                        if not np.array_equal(np.isfinite(values),donor):
                            raise RuntimeError(f"donor mask differs for class {human+1} {field} month {month+1}")
                        result=values.copy(); unresolved=missing.copy()
                        if human == 15 and b3_mask.any():
                            b3_name=f"{field}_climatology"
                            patch=np.ma.asarray(b3[b3_name][month]).astype("f4").filled(np.nan)
                            result[b3_mask]=patch[b3_mask]; unresolved[b3_mask]=False
                        nearest=(nearest_source.reshape(target.shape)>=0) & unresolved
                        if nearest.any():
                            result.flat[np.flatnonzero(nearest)]=values.flat[nearest_source[np.flatnonzero(nearest)]]
                            unresolved[nearest]=False
                        for band in np.unique(band_index):
                            rows=band_index==band; fill=unresolved[rows]
                            reference=values[rows][np.isfinite(values[rows])]
                            if fill.any() and reference.size:
                                block=result[rows]; block[fill]=np.float32(np.median(reference)); result[rows]=block
                                block_unresolved=unresolved[rows]; block_unresolved[fill]=False; unresolved[rows]=block_unresolved
                        if unresolved.any():
                            reference=values[donor]
                            if not reference.size: raise RuntimeError(f"no donors for class {human+1} {field} month {month+1}")
                            result[unresolved]=np.float32(np.median(reference)); unresolved[:]=False
                        if np.any(target & ~np.isfinite(result)):
                            raise RuntimeError(f"unresolved class {human+1} {field} month {month+1}")
                        dataset[field][human,month]=result
                        if field=="LAI" and month==0:
                            nearest_mask=(nearest_source.reshape(target.shape)>=0) & spatial_missing
                            counts["nearest_500km"]=int(nearest_mask.sum())
                            after_nearest=spatial_missing & ~nearest_mask
                            band_count=0
                            for band in np.unique(band_index):
                                rows=band_index==band
                                if np.isfinite(values[rows]).any(): band_count+=int(after_nearest[rows].sum())
                            counts["latitude_band"]=band_count
                            counts["global"]=int(after_nearest.sum())-band_count
                finite_distance=nearest_km[np.isfinite(nearest_km)]
                summaries.append({"class_id":human+1,"missing_cells":int(missing.sum()),**counts,"nearest_distance_km_max":float(finite_distance.max(initial=0))})
                dataset.sync()
            dataset.product_status="B4 complete 16-class static vegetation component; natural future-union canopy patched; pending B5 QA"
            dataset.natural_canopy_patch="same-class same-month <=500 km, 5-degree latitude band median, global class-month median; class16 B3 first"
        partial.replace(args.output)
    except BaseException:
        # Keep a failed partial for forensic inspection; never replace the source.
        raise
    payload={"schema_version":1,"status":"pass","classes":summaries,"total_missing_cells":sum(item["missing_cells"] for item in summaries),"output":{"path":str(args.output.resolve()),"sha256":sha256(args.output)},"source":{"path":str(args.source.resolve()),"sha256":sha256(args.source)},"b3_barren":{"path":str(args.b3_barren.resolve()),"sha256":sha256(args.b3_barren)}}
    args.manifest.write_text(json.dumps(payload,indent=2)+"\n")
    return 0


if __name__ == "__main__": raise SystemExit(main())
