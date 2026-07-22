"""Run one class-conditioned QA sample selected from a frozen inventory."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from urllib.parse import urlparse

import numpy as np

from vic_parameter.netcdf import write_netcdf_atomic

from .class_conditioned import aggregate_by_vegetation_class
from .class_conditioned_cli import plot_classes
from .continuous import CONTINUOUS_PRODUCTS
from .download import load_inventory


PRODUCT_KEYS = {
    "MCD15A2H": "MCD15A2H_LAI",
    "MCD43A3": "MCD43A3_WSA",
    "MOD13A1": "MOD13A1_NDVI",
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="vic-modis-qa-matrix")
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--index", type=int, required=True)
    parser.add_argument("--input-root", type=Path, required=True)
    parser.add_argument("--mcd12-root", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--map-root", type=Path, required=True)
    parser.add_argument("--report-root", type=Path, required=True)
    parser.add_argument("--oversample", type=int, default=20)
    args = parser.parse_args(argv)
    document = load_inventory(args.inventory)
    if not 0 <= args.index < document["count"]:
        raise IndexError(f"index {args.index} outside inventory")
    item = document["granules"][args.index]
    product = PRODUCT_KEYS[item["product"]]
    name = Path(urlparse(item["url"]).path).name
    source = args.input_root / item["product"] / str(item["year"]) / item["tile"] / name
    land_cover_candidates = sorted(
        (args.mcd12_root / "MCD12Q1" / str(item["year"]) / item["tile"]).glob("*.hdf")
    )
    if not source.is_file():
        raise FileNotFoundError(source)
    if len(land_cover_candidates) != 1:
        raise ValueError(f"Expected one MCD12Q1 file, found {land_cover_candidates}")
    stem = f"{product}_{item['year']}{item['doy']:03d}_{item['tile']}_os{args.oversample}"
    output = args.output_root / f"{stem}.nc"
    map_path = args.map_root / f"{stem}.png"
    report_path = args.report_root / f"{stem}.json"
    for path in (output, map_path, report_path):
        if path.exists():
            raise FileExistsError(f"Refusing to overwrite: {path}")

    dataset = aggregate_by_vegetation_class(
        source,
        land_cover_candidates[0],
        product=product,
        oversample=args.oversample,
    )
    variable = CONTINUOUS_PRODUCTS[product].output_name
    strict = dataset[f"{variable}_strict"]
    usable = dataset[f"{variable}_usable"]

    def value_range(array):
        values = array.values
        finite = values[np.isfinite(values)]
        return [float(finite.min()), float(finite.max())] if finite.size else None

    statistics = {
        "inventory_index": args.index,
        "product": product,
        "tile": item["tile"],
        "year": item["year"],
        "doy": item["doy"],
        "strict_class_cells": int(strict.count()),
        "usable_class_cells": int(usable.count()),
        "strict_range": value_range(strict),
        "usable_range": value_range(usable),
        "strict_valid_subcells": int(dataset.class_valid_subcell_count_strict.sum()),
        "usable_valid_subcells": int(dataset.class_valid_subcell_count_usable.sum()),
    }
    write_netcdf_atomic(dataset, output)
    plot_classes(dataset, product, map_path)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = report_path.with_suffix(report_path.suffix + ".partial")
    temporary.write_text(json.dumps(statistics, indent=2, sort_keys=True) + "\n")
    temporary.replace(report_path)
    dataset.close()
    print(json.dumps(statistics, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
