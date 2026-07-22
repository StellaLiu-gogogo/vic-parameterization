"""Command-line interface for MODIS acquisition."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .download import download_granule, load_inventory
from .inventory import query_inventory, write_inventory
from .products import PRODUCTS
from .verify import verify_year, write_report


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="vic-modis")
    subparsers = parser.add_subparsers(dest="command", required=True)

    inventory = subparsers.add_parser("inventory", help="query CMR and freeze a list")
    inventory.add_argument("--product", required=True, choices=sorted(PRODUCTS))
    inventory.add_argument("--start", required=True, help="ISO-8601 UTC start")
    inventory.add_argument("--end", required=True, help="ISO-8601 UTC end")
    inventory.add_argument("--tile", action="append", default=[])
    inventory.add_argument(
        "--bounding-box",
        nargs=4,
        type=float,
        metavar=("WEST", "SOUTH", "EAST", "NORTH"),
    )
    inventory.add_argument("--output", type=Path, required=True)

    download = subparsers.add_parser("download-one", help="download one inventory row")
    download.add_argument("--inventory", type=Path, required=True)
    download.add_argument("--index", type=int, required=True)
    download.add_argument("--output-dir", type=Path, required=True)
    download.add_argument("--netrc", type=Path, default=Path.home() / ".netrc")
    download.add_argument(
        "--cookie-jar", type=Path, default=Path.home() / ".urs_cookies"
    )
    download.add_argument("--minimum-free-gib", type=float, default=20.0)

    download_year = subparsers.add_parser(
        "download-year", help="download one product-year from a frozen inventory"
    )
    download_year.add_argument("--inventory", type=Path, required=True)
    download_year.add_argument("--year", type=int, required=True)
    download_year.add_argument("--output-root", type=Path, required=True)
    download_year.add_argument("--netrc", type=Path, default=Path.home() / ".netrc")
    download_year.add_argument("--cookie-jar", type=Path, required=True)
    download_year.add_argument("--minimum-free-gib", type=float, default=20.0)

    verify = subparsers.add_parser(
        "verify-year", help="compare one downloaded year with a frozen inventory"
    )
    verify.add_argument("--inventory", type=Path, required=True)
    verify.add_argument("--year", type=int, required=True)
    verify.add_argument("--output-root", type=Path, required=True)
    verify.add_argument("--report", type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.command == "inventory":
        tiles = set(args.tile) or None
        bounding_box = tuple(args.bounding_box) if args.bounding_box else None
        granules = query_inventory(
            args.product,
            args.start,
            args.end,
            tiles=tiles,
            bounding_box=bounding_box,
        )
        query = {
            "product": args.product,
            "start": args.start,
            "end": args.end,
            "tiles": sorted(tiles) if tiles else None,
            "bounding_box": bounding_box,
        }
        output = write_inventory(granules, args.output, query=query)
        print(json.dumps({"inventory": str(output), "count": len(granules)}))
        return 0

    if args.command == "verify-year":
        report = verify_year(args.inventory, args.year, args.output_root)
        if args.report:
            write_report(report, args.report)
        print(json.dumps(report, sort_keys=True))
        return 0 if report["complete"] else 2

    document = load_inventory(args.inventory)
    if args.command == "download-year":
        selected = [item for item in document["granules"] if item["year"] == args.year]
        if not selected:
            raise ValueError(f"Inventory contains no granules for {args.year}")
        completed = 0
        for granule in selected:
            destination = (
                args.output_root
                / granule["product"]
                / str(granule["year"])
                / granule["tile"]
            )
            result = download_granule(
                granule,
                destination,
                netrc=args.netrc,
                cookie_jar=args.cookie_jar,
                minimum_free_bytes=round(args.minimum_free_gib * 1024**3),
            )
            completed += 1
            print(json.dumps(result.__dict__, sort_keys=True), flush=True)
        print(json.dumps({"year": args.year, "completed": completed}), flush=True)
        return 0

    if not 0 <= args.index < document["count"]:
        raise IndexError(f"index {args.index} outside inventory")
    result = download_granule(
        document["granules"][args.index],
        args.output_dir,
        netrc=args.netrc,
        cookie_jar=args.cookie_jar,
        minimum_free_bytes=round(args.minimum_free_gib * 1024**3),
    )
    print(json.dumps(result.__dict__, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
