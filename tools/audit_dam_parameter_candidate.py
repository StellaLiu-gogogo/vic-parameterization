#!/usr/bin/env python3
"""Acceptance checks for a VIC dam parameter NetCDF.

Every check mirrors an assumption the VIC-WUR dams plugin makes at runtime, so a
failure means VIC will abort, silently drop dams, or mis-map the service
network.  Replaces the legacy ``09check.py``, which only looked for empty
service slices.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from netCDF4 import Dataset

from vic_parameter.dams.inputs import COORDINATE_TOLERANCE, load_domain_mask

NAT_INPUT = Path("/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input")
REPO = Path(__file__).resolve().parents[1]

REQUIRED = {
    "id_map": ("lat", "lon"),
    "id": ("dam_class",),
    "type": ("dam_class",),
    "year": ("dam_class",),
    "capacity": ("dam_class",),
    "inflow_fraction": ("dam_class",),
    "Nservice": ("dam_class",),
    "service": ("dam_class", "lat", "lon"),
    "service_fraction": ("dam_class", "lat", "lon"),
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-nc", type=Path, required=True)
    parser.add_argument("--domain-nc", type=Path, default=NAT_INPUT / "vic_global_5min_domain_nogl.nc")
    parser.add_argument("--sample", type=int, default=400,
                        help="dam_class slices opened for the 3D checks; 0 means all")
    parser.add_argument("--json-out", type=Path, default=None)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    results: list[dict] = []

    def check(name: str, passed: bool, detail: object = "") -> None:
        results.append({"check": name, "status": "PASS" if passed else "FAIL", "detail": str(detail)})
        print(f"[{'PASS' if passed else 'FAIL'}] {name}" + (f"  -- {detail}" if detail != "" else ""))

    mask, domain_lat, domain_lon = load_domain_mask(args.domain_nc)[:3]
    nc = Dataset(str(args.input_nc))

    missing = [name for name in REQUIRED if name not in nc.variables]
    check("all VIC-required variables present", not missing, f"missing: {missing}")
    wrong_dims = {
        name: nc[name].dimensions
        for name, dims in REQUIRED.items()
        if name in nc.variables and tuple(nc[name].dimensions) != dims
    }
    check(
        "dimension order matches VIC's hyperslab reads "
        "(service/service_fraction must be dam_class,lat,lon)",
        not wrong_dims, wrong_dims,
    )

    n_dam = nc.dimensions["dam_class"].size
    ny, nx = nc.dimensions["lat"].size, nc.dimensions["lon"].size
    check("grid shape matches the domain file", (ny, nx) == mask.shape, f"{(ny, nx)} vs {mask.shape}")
    d_lat = np.abs(nc["lat"][:] - domain_lat).max()
    d_lon = np.abs(nc["lon"][:] - domain_lon).max()
    check(f"lat/lon within VIC's {COORDINATE_TOLERANCE} degree domain tolerance",
          d_lat <= COORDINATE_TOLERANCE and d_lon <= COORDINATE_TOLERANCE,
          f"max dlat={d_lat:.5f} max dlon={d_lon:.5f}")

    def raw(name: str) -> np.ndarray:
        nc[name].set_auto_mask(False)
        return np.asarray(nc[name][:])

    id_map = raw("id_map").astype(np.int64)
    ids = raw("id").astype(np.int64)
    types, years = raw("type"), raw("year")
    capacity, inflow = raw("capacity"), raw("inflow_fraction")
    n_service = raw("Nservice").astype(np.int64)

    active_ids = id_map[mask]
    check("id_map is unique over domain-active cells",
          len(np.unique(active_ids)) == active_ids.size,
          f"{active_ids.size - len(np.unique(active_ids))} duplicates")
    check("every dam id resolves to an active cell in id_map",
          bool(np.isin(ids, active_ids).all()),
          f"{int((~np.isin(ids, active_ids)).sum())} dams unmatched")
    check("dam ids unique (informational: the plugin supports several dams per cell)",
          True, f"{n_dam - len(np.unique(ids))} cells carry more than one dam_class")

    check("type is 0 or 1 (dam_set_info calls log_err otherwise)",
          bool(np.isin(types, [0, 1]).all()),
          dict(zip(*(a.tolist() for a in np.unique(types, return_counts=True)))))
    check("year in [0, 65535] -- the plugin stores it in an unsigned short, so a "
          "negative value wraps to 65535 and the dam never activates",
          bool((years >= 0).all() and (years < 65536).all()),
          f"min={years.min()} max={years.max()}")
    check("capacity finite and positive",
          bool(np.isfinite(capacity).all() and (capacity > 0).all()), f"min={np.nanmin(capacity)}")
    check("inflow_fraction in (0, 1]",
          bool(np.isfinite(inflow).all() and (inflow > 0).all() and (inflow <= 1).all()),
          f"min={np.nanmin(inflow)} max={np.nanmax(inflow)}")
    check("Nservice >= 1 for every dam (0 leaves the dam unable to see demand)",
          bool((n_service >= 1).all()), f"{int((n_service < 1).sum())} dams below 1")

    indices = (
        np.arange(n_dam)
        if not args.sample or args.sample >= n_dam
        else np.unique(np.linspace(0, n_dam - 1, args.sample).astype(int))
    )
    nc["service"].set_auto_mask(False)
    nc["service_fraction"].set_auto_mask(False)
    bad_count = bad_value = bad_fraction = bad_mask = 0
    for index in indices:
        service = np.asarray(nc["service"][index, :, :])
        fraction = np.asarray(nc["service_fraction"][index, :, :])
        hit = service > 0
        if hit.sum() != n_service[index]:
            bad_count += 1
        if hit.any() and not (service[hit] == ids[index]).all():
            bad_value += 1
        if (hit & ~mask).any():
            bad_mask += 1
        values = fraction[hit]
        if not (np.isfinite(values).all() and (values > 0).all() and (values <= 1).all()):
            bad_fraction += 1

    n = len(indices)
    check(f"Nservice equals the number of service>0 cells ({n} slices sampled)",
          bad_count == 0, f"{bad_count}/{n} mismatched")
    check("service stores the dam's cell id, not the serviced cell's own id "
          "(dam_init.c matches ivar[i] against id_map[k])", bad_value == 0, f"{bad_value}/{n} wrong")
    check("no service cell outside the domain mask (VIC scatters active cells only)",
          bad_mask == 0, f"{bad_mask}/{n} affected")
    check("service_fraction finite and in (0, 1] wherever service > 0",
          bad_fraction == 0, f"{bad_fraction}/{n} wrong")
    nc.close()

    failed = sum(entry["status"] == "FAIL" for entry in results)
    print(f"\n{len(results) - failed}/{len(results)} checks passed for {args.input_nc.name}")
    print(f"  dam_class={n_dam}  Nservice: sum={n_service.sum()} "
          f"mean={n_service.mean():.1f} max={n_service.max()}")
    print(f"  size={args.input_nc.stat().st_size / 1e6:.1f} MB")
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(
            {"file": str(args.input_nc), "n_dam_class": int(n_dam),
             "slices_sampled": int(n), "checks": results}, indent=2))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
