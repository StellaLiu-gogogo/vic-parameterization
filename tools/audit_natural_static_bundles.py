#!/usr/bin/env python3
"""Release-blocking QA for paired Root-A/Root-B NAT-S parameter bundles."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cartopy.crs as ccrs
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import netCDF4
import numpy as np


SNOW = ("elev", "AreaFract", "elevation", "Pfactor")
VEG = ("Cv", "Nveg", "LAI", "fcanopy", "albedo")
ROOT = ("root_depth", "root_fract")
LIBRARY = ("overstory", "rarc", "rmin", "RGL", "rad_atten", "wind_atten", "trunk_ratio", "wind_h", "displacement", "veg_rough")


def equal_variable(left, right, block=16):
    if left.dimensions != right.dimensions or left.shape != right.shape: return False
    def equal_values(a, b):
        a = np.ma.asarray(a); b = np.ma.asarray(b)
        a_mask = np.ma.getmaskarray(a); b_mask = np.ma.getmaskarray(b)
        if not np.array_equal(a_mask, b_mask):
            return False
        valid = ~a_mask
        a_values = np.asarray(a.data)[valid]; b_values = np.asarray(b.data)[valid]
        if np.issubdtype(a_values.dtype, np.floating):
            return bool(np.array_equal(a_values, b_values, equal_nan=True))
        return bool(np.array_equal(a_values, b_values))
    if left.ndim == 0: return equal_values(left[...], right[...])
    for start in range(0, left.shape[0], block):
        if not equal_values(left[start:start + block], right[start:start + block]): return False
    return True


def plot(data, lon, lat, path, title, label, cmap, vmin=None, vmax=None):
    fig = plt.figure(figsize=(14, 6.6)); ax = plt.axes(projection=ccrs.Robinson()); ax.set_global()
    mesh = ax.pcolormesh(lon[::2], lat[::2], data[::2, ::2], transform=ccrs.PlateCarree(), shading="auto", cmap=cmap, vmin=vmin, vmax=vmax)
    ax.coastlines(linewidth=.45); ax.set_title(title)
    bar = fig.colorbar(mesh, ax=ax, orientation="horizontal", pad=.055, shrink=.82); bar.set_label(label)
    path.parent.mkdir(parents=True, exist_ok=True); fig.savefig(path, dpi=180, bbox_inches="tight"); plt.close(fig)


def main():
    p = argparse.ArgumentParser()
    for name in ("root-a-bundle", "root-b-bundle", "soil", "snow", "vegetation", "root-a", "root-b", "library", "output-dir", "manifest"):
        p.add_argument("--" + name, required=True)
    args = p.parse_args(); out = Path(args.output_dir); manifest = Path(args.manifest)
    paths = {key: Path(getattr(args, key.replace("-", "_"))) for key in ("root-a-bundle", "root-b-bundle", "soil", "snow", "vegetation", "root-a", "root-b", "library")}
    handles = {key: netCDF4.Dataset(path) for key, path in paths.items()}
    try:
        a, b, soil = handles["root-a-bundle"], handles["root-b-bundle"], handles["soil"]
        expected_dims = {name: len(dim) for name, dim in soil.dimensions.items()}
        report = {"schema_version": 1, "status": "failed", "inputs": {k: str(v.resolve()) for k,v in paths.items()}, "bundles": {}, "source_identity": {}, "figures": []}
        for label, bundle in (("Root-A", a), ("Root-B", b)):
            dims = {name: len(dim) for name, dim in bundle.dimensions.items()}
            report["bundles"][label] = {
                "dimensions_exact": dims == expected_dims,
                "coordinates_exact": bool(np.array_equal(bundle["lat"][:], soil["lat"][:]) and np.array_equal(bundle["lon"][:], soil["lon"][:])),
                "root_variant_attribute": getattr(bundle, "root_variant", None),
                "explicit_replacements": sorted(getattr(bundle, "explicit_replacements", "").split()),
                "all_noncoordinate_data_zlib": all(var.filters().get("zlib", False) for name,var in bundle.variables.items() if var.ndim and name not in bundle.dimensions),
            }
        mappings = {
            "snow": (handles["snow"], SNOW), "vegetation": (handles["vegetation"], VEG),
            "library": (handles["library"], LIBRARY),
        }
        for label, bundle, root_source in (("Root-A", a, handles["root-a"]), ("Root-B", b, handles["root-b"])):
            identities = {}
            for source_label, (source, names) in mappings.items():
                identities[source_label] = {name: equal_variable(bundle[name], source[name]) for name in names}
            identities["root"] = {name: equal_variable(bundle[name], root_source[name]) for name in ROOT}
            inherited = [name for name in soil.variables if name not in set(SNOW + VEG + ROOT + LIBRARY)]
            identities["soil_template_inherited"] = {name: equal_variable(bundle[name], soil[name]) for name in inherited}
            report["source_identity"][label] = identities

        active = np.ma.filled(a["run_cell"][:], 0).astype(bool); cv = np.ma.filled(a["Cv"][:], np.nan)
        closure = np.nansum(cv, axis=0); expected_nveg = np.count_nonzero(np.nan_to_num(cv[:13]) > 0, axis=0)
        area = np.ma.filled(a["AreaFract"][:], np.nan); pfactor = np.ma.filled(a["Pfactor"][:], np.nan); band_elev = np.ma.filled(a["elevation"][:], np.nan); elev = np.ma.filled(a["elev"][:], np.nan)
        science = {
            "active_cells": int(active.sum()),
            "cv_closure_bad_cells": int(np.count_nonzero(active & ~np.isclose(closure, 1, atol=1e-5))),
            "nveg_mismatch_cells": int(np.count_nonzero(active & (a["Nveg"][:] != expected_nveg))),
            "area_fraction_closure_bad_cells": int(np.count_nonzero(active & ~np.isclose(np.sum(area, axis=0), 1, atol=1e-6))),
            "precipitation_fraction_closure_bad_cells": int(np.count_nonzero(active & ~np.isclose(np.sum(pfactor, axis=0), 1, atol=1e-6))),
            "weighted_snow_elevation_identity_bad_cells": int(np.count_nonzero(active & ~np.isclose(np.sum(area * band_elev, axis=0), elev, atol=1e-3))),
            "root_fraction_bad_tiles": {},
        }
        for label, bundle in (("Root-A", a), ("Root-B", b)):
            bad = 0
            for klass in range(14):
                present = active & (cv[klass] > 0); fractions = np.ma.filled(bundle["root_fract"][klass], np.nan)
                expected = 0 if klass in (10, 13) else 1
                bad += int(np.count_nonzero(present & ~np.isclose(np.nansum(fractions, axis=0), expected, atol=1e-6)))
            science["root_fraction_bad_tiles"][label] = bad
        report["science_checks"] = science

        lon, lat = np.asarray(a["lon"][:]), np.asarray(a["lat"][:]); dominant = np.argmax(np.nan_to_num(cv, nan=-1), axis=0).astype(float)+1; dominant[~active]=np.nan
        snow_count = np.sum(area > 0, axis=0).astype(float); snow_count[~active]=np.nan
        soil_depth = np.ma.filled(a["depth"][:], np.nan).sum(axis=0); soil_depth[~active]=np.nan
        for data, filename, title, label, cmap, lo, hi in (
            (dominant,"global_nat-s-bundle_dominant-vic14-class.png","NAT-S bundle | dominant VIC14 class | global","VIC class","tab20",1,14),
            (snow_count,"global_nat-s-bundle_active-snow-band-count.png","NAT-S bundle | active snow-band count | global","bands","viridis",1,5),
            (soil_depth,"global_nat-s-bundle_total-soil-depth-m.png","NAT-S bundle | final SoilGrids2/Cosby v10 total soil depth | global","m","terrain",0,None),
        ):
            path=out/filename; plot(data,lon,lat,path,title,label,cmap,lo,hi); report["figures"].append(str(path.resolve()))
        identity_ok = all(all(all(values.values()) for values in groups.values()) for groups in report["source_identity"].values())
        metadata_ok = all(v["dimensions_exact"] and v["coordinates_exact"] and v["all_noncoordinate_data_zlib"] and len(v["explicit_replacements"]) == len(SNOW+VEG+ROOT+LIBRARY) for v in report["bundles"].values())
        science_ok = all(science[k] == 0 for k in ("cv_closure_bad_cells","nveg_mismatch_cells","area_fraction_closure_bad_cells","precipitation_fraction_closure_bad_cells","weighted_snow_elevation_identity_bad_cells")) and not any(science["root_fraction_bad_tiles"].values())
        report["status"] = "passed_bundle_release_qa_pending_VIC_smoke" if identity_ok and metadata_ok and science_ok else "failed"
        manifest.parent.mkdir(parents=True, exist_ok=True); manifest.write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
        if report["status"] == "failed": raise SystemExit("bundle QA failed")
    finally:
        for handle in handles.values(): handle.close()


if __name__ == "__main__": main()
