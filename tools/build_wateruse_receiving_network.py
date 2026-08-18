#!/usr/bin/env python3
"""Build the VIC water-use receiving network from the official routing product.

Reads a YAML configuration, generates the remote-withdrawal links, validates
them against every hard constraint the VIC water-use plugin imposes, and writes
a compressed NetCDF parameter file plus a structured QA summary.

Nothing is written unless the QA summary passes, unless ``--allow-failed-qa``
is given (diagnostic runs only -- such a file must never be handed to VIC).
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import netCDF4
import numpy as np
import xarray as xr
import yaml

from vic_parameter.wateruse_receiving import (
    ReceivingConfig,
    add_delta_outlet_links,
    assemble_fields,
    candidate_links,
    flow_order_and_accumulation,
    routing_graph_from_fields,
    select_top_sources,
)
from vic_parameter.wateruse_decomposition import build_decomposition
from vic_parameter.wateruse_receiving_qa import check_network


def sha256sum(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def bbox_mask(lat: np.ndarray, lon: np.ndarray, bbox: dict) -> np.ndarray:
    lat_ok = (lat >= bbox["lat_min"]) & (lat <= bbox["lat_max"])
    lon_ok = (lon >= bbox["lon_min"]) & (lon <= bbox["lon_max"])
    return lat_ok[:, None] & lon_ok[None, :]


def write_netcdf(path: Path, fields: dict, lat, lon, attrs: dict, pumping: np.ndarray | None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    receiving = fields["receiving"]
    n_levels = receiving.shape[0]

    with netCDF4.Dataset(path, "w", format="NETCDF4") as ds:
        ds.createDimension("lat", lat.size)
        ds.createDimension("lon", lon.size)
        ds.createDimension("wu_receiving", n_levels)

        v = ds.createVariable("lat", "f8", ("lat",))
        v.units, v.axis = "degrees_north", "Y"
        v.standard_name, v.long_name = "latitude", "latitude of grid cell center"
        v[:] = lat
        v = ds.createVariable("lon", "f8", ("lon",))
        v.units, v.axis = "degrees_east", "X"
        v.standard_name, v.long_name = "longitude", "longitude of grid cell center"
        v[:] = lon
        v = ds.createVariable("wu_receiving", "i4", ("wu_receiving",))
        v.units, v.axis = "1", "Z"
        v.long_name = "remote water-use source slot index"
        v[:] = np.arange(n_levels, dtype=np.int32)

        kw = dict(zlib=True, complevel=4, fill_value=np.int32(-1))
        v = ds.createVariable("receiving_id", "i4", ("lat", "lon"), **kw)
        v.units = "1"
        v.long_name = "global 1-based linear cell ID (equals routing downstream_id)"
        v[:] = fields["receiving_id"]

        v = ds.createVariable("Nreceiving", "i4", ("lat", "lon"), **kw)
        v.units = "1"
        v.long_name = "number of cells that withdraw water FROM this cell"
        v.comment = (
            "Counted at the supplying cell. VIC reads this as wu_con[i].nreceiving "
            "and compares it with the number of cells that list this cell in the "
            "'receiving' variable (wu_init.c:109-122)."
        )
        v[:] = fields["Nreceiving"]

        v = ds.createVariable(
            "receiving", "i4", ("wu_receiving", "lat", "lon"),
            chunksizes=(1, min(256, lat.size), min(256, lon.size)), **kw
        )
        v.units = "1"
        v.long_name = "receiving_id of the cells this cell withdraws water FROM"
        v.comment = (
            "Stored at the DEMANDING cell and holding SUPPLIER ids; 0 marks an "
            "unused slot. Despite the historical variable name this is not the "
            "list of cells that receive water. See wu_init.c:89-106."
        )
        v[:] = receiving

        if pumping is not None:
            v = ds.createVariable(
                "pumping_capacity", "f4", ("lat", "lon"),
                zlib=True, complevel=4, fill_value=np.float32(-1),
            )
            v.units = "m3 day-1"
            v.long_name = "groundwater pumping capacity per grid cell"
            v.comment = "Consumed by the coupled MODFLOW model, not by VIC."
            v[:] = pumping

        for key, value in attrs.items():
            setattr(ds, key, value if isinstance(value, str) else json.dumps(value))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("config", type=Path)
    parser.add_argument("--pilot", help="name of a pilot region defined in the config")
    parser.add_argument("--allow-failed-qa", action="store_true")
    args = parser.parse_args()

    cfg = yaml.safe_load(args.config.read_text())
    params = ReceivingConfig(**cfg["parameters"])

    routing_path = Path(cfg["inputs"]["routing"])
    routing = xr.open_dataset(routing_path, decode_timedelta=False)
    graph = routing_graph_from_fields(
        routing["downstream_id"].values,
        routing["downstream"].values,
        routing["cell_area"].values,
        routing["lat"].values,
        routing["lon"].values,
    )
    print(f"active cells: {int(graph.active.sum())}", flush=True)

    ford, acc = flow_order_and_accumulation(graph)
    print(f"ford max {int(ford.max())}, max upstream area {acc.max() / 1e6:.4g} km2", flush=True)

    mask = None
    region = "global"
    if args.pilot:
        region = args.pilot
        mask = bbox_mask(routing["lat"].values, routing["lon"].values, cfg["pilots"][args.pilot])
        print(f"pilot '{region}': {int((mask & graph.active.reshape(mask.shape)).sum())} demander cells", flush=True)

    dem, sup, dist, sacc = candidate_links(graph, ford, acc, params, demander_mask=mask)
    print(f"candidate links: {dem.size}", flush=True)
    dem, sup = select_top_sources(dem, sup, dist, sacc, params.max_sources)
    print(f"after top-{params.max_sources} selection: {dem.size}", flush=True)

    n_delta = 0
    delta_cfg = cfg["inputs"].get("delta")
    if delta_cfg:
        delta = xr.open_dataset(delta_cfg["file"])[delta_cfg["variable"]].values
        delta_mask = np.isfinite(delta) & (delta > 0)
        if mask is not None:
            delta_mask &= mask
        before = dem.size
        dem, sup = add_delta_outlet_links(graph, ford, delta_mask, dem, sup)
        n_delta = dem.size - before
        print(f"delta -> basin outlet links added: {n_delta}", flush=True)

    # Co-generate the water-use decomposition: links that would merge routing
    # basins beyond the size cap are dropped rather than silently discarded by
    # VIC at run time (see wateruse_decomposition module docstring).
    routing_basin = xr.open_dataset(cfg["inputs"]["decomposition"])["routing_basin"].values
    decomp = build_decomposition(
        routing_basin,
        graph.active.reshape(graph.shape),
        dem,
        sup,
        priority=acc[sup],
        n_groups=int(cfg["decomposition"]["n_groups"]),
        cap=cfg["decomposition"].get("cap"),
    )
    print(json.dumps(decomp["summary"], indent=2), flush=True)
    dem, sup = dem[decomp["accepted"]], sup[decomp["accepted"]]
    group = decomp["group_field"]

    fields = assemble_fields(graph, dem, sup, params.max_sources + 1)
    summary = check_network(graph, fields, group_2d=group)
    summary["decomposition"] = decomp["summary"]
    summary.update(
        {
            "region": region,
            "parameters": vars(params),
            "routing_product": str(routing_path),
            "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "delta_outlet_links": n_delta,
        }
    )
    print(json.dumps(summary, indent=2, default=str), flush=True)

    qa_path = Path(cfg["outputs"]["qa_dir"]) / f"wateruse_receiving_qa_{region}.json"
    qa_path.parent.mkdir(parents=True, exist_ok=True)
    qa_path.write_text(json.dumps(summary, indent=2, default=str))
    print(f"QA summary -> {qa_path}", flush=True)

    if not summary["passed"] and not args.allow_failed_qa:
        raise SystemExit("QA failed; parameter file not written (use --allow-failed-qa to override)")

    out_path = Path(cfg["outputs"]["netcdf_dir"]) / cfg["outputs"]["filename_template"].format(region=region)
    write_netcdf(
        out_path,
        fields,
        routing["lat"].values,
        routing["lon"].values,
        attrs={
            "title": "VIC global 5 arc-minute water-use parameters (remote withdrawal network)",
            "Conventions": "CF-1.8",
            "source_routing": str(routing_path),
            "source_decomposition": str(cfg["inputs"]["decomposition"]),
            "generation_parameters": vars(params),
            "decomposition_groups": int(decomp["summary"]["n_groups"]),
            "region": region,
            "qa_summary": str(qa_path),
            "history": f"{summary['generated_utc']} tools/build_wateruse_receiving_network.py {args.config}",
        },
        pumping=None,
    )
    print(f"parameter file -> {out_path} ({out_path.stat().st_size / 1e6:.1f} MB)", flush=True)
    print(f"sha256 {sha256sum(out_path)}", flush=True)

    dec_path = Path(cfg["outputs"]["netcdf_dir"]) / cfg["outputs"]["decomposition_template"].format(region=region)
    with netCDF4.Dataset(dec_path, "w", format="NETCDF4") as ds:
        ds.createDimension("lat", routing["lat"].size)
        ds.createDimension("lon", routing["lon"].size)
        v = ds.createVariable("lat", "f8", ("lat",)); v.units = "degrees_north"; v[:] = routing["lat"].values
        v = ds.createVariable("lon", "f8", ("lon",)); v.units = "degrees_east"; v[:] = routing["lon"].values
        v = ds.createVariable("basin", "i4", ("lat", "lon"), zlib=True, complevel=4, fill_value=np.int32(-1))
        v.units = "1"
        v.long_name = "VIC FILE decomposition group ID (water-use aware)"
        v.description = (
            "Routing basins merged only where a remote-withdrawal link crosses "
            "them, subject to a component size cap, then packed into groups. "
            "Every receiving link stays inside one group."
        )
        v[:] = group
        v = ds.createVariable("routing_basin", "i4", ("lat", "lon"), zlib=True, complevel=4, fill_value=np.int32(-1))
        v.units = "1"
        v.long_name = "Routing basin ID defined by terminal cell"
        v[:] = np.where(np.isfinite(routing_basin), routing_basin, -1).astype(np.int32)
        ds.title = "VIC global 5 arc-minute water-use aware FILE decomposition"
        ds.Conventions = "CF-1.8"
        ds.source_routing = str(routing_path)
        ds.source_receiving_network = str(out_path)
        ds.summary = json.dumps(decomp["summary"])
        ds.history = f"{summary['generated_utc']} tools/build_wateruse_receiving_network.py {args.config}"
    print(f"decomposition -> {dec_path} ({dec_path.stat().st_size / 1e6:.1f} MB)", flush=True)
    print(f"sha256 {sha256sum(dec_path)}", flush=True)


if __name__ == "__main__":
    main()
