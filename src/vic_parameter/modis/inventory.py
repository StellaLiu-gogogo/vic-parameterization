"""Build deterministic download inventories from NASA CMR."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .products import PRODUCTS

CMR_GRANULES = "https://cmr.earthdata.nasa.gov/search/granules.json"
TILE_PATTERN = re.compile(r"\.h(?P<h>\d{2})v(?P<v>\d{2})\.")
DATE_PATTERN = re.compile(r"\.A(?P<year>\d{4})(?P<doy>\d{3})\.")


@dataclass(frozen=True)
class Granule:
    product: str
    concept_id: str
    granule_id: str
    producer_granule_id: str
    year: int
    doy: int
    tile: str
    url: str
    size_bytes: int | None
    time_start: str


def _utc_datetime(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _nominal_datetime(granule: Granule) -> datetime:
    return datetime(granule.year, 1, 1, tzinfo=timezone.utc) + timedelta(
        days=granule.doy - 1
    )


def _tile_intersects_latitude(tile: str, south: float, north: float) -> bool:
    """Test the fixed 10-degree MODIS vertical tile band against a latitude range."""
    match = re.fullmatch(r"h\d{2}v(?P<v>\d{2})", tile)
    if match is None:
        raise ValueError(f"Invalid MODIS tile identifier: {tile}")
    vertical = int(match.group("v"))
    tile_north = 90.0 - 10.0 * vertical
    tile_south = tile_north - 10.0
    return tile_south < north and tile_north > south


def _science_url(links: list[dict[str, Any]]) -> str:
    candidates: list[str] = []
    for link in links:
        href = link.get("href", "")
        if link.get("inherited") is True:
            continue
        if (
            href.startswith("https://")
            and href.lower().split("?")[0].endswith((".hdf", ".h5", ".nc", ".nc4"))
        ):
            candidates.append(href)
    if len(candidates) != 1:
        raise ValueError(f"Expected exactly one science-data link, found {candidates}")
    return candidates[0]


def _parse_entry(product: str, entry: dict[str, Any]) -> Granule:
    name = entry.get("producer_granule_id") or entry["title"]
    tile_match = TILE_PATTERN.search(name)
    date_match = DATE_PATTERN.search(name)
    if tile_match is None or date_match is None:
        raise ValueError(f"Unrecognised MODIS granule name: {name}")
    size_mb = entry.get("granule_size")
    # CMR's legacy granule_size field is expressed in mebibytes despite the
    # historical "MB" label used by some clients.
    size_bytes = None if size_mb in (None, "") else round(float(size_mb) * 1024**2)
    return Granule(
        product=product,
        concept_id=entry["id"],
        granule_id=entry["title"],
        producer_granule_id=name,
        year=int(date_match.group("year")),
        doy=int(date_match.group("doy")),
        tile=f"h{tile_match.group('h')}v{tile_match.group('v')}",
        url=_science_url(entry.get("links", [])),
        size_bytes=size_bytes,
        time_start=entry["time_start"],
    )


def query_inventory(
    product: str,
    start: str,
    end: str,
    *,
    tiles: set[str] | None = None,
    bounding_box: tuple[float, float, float, float] | None = None,
    page_size: int = 2000,
    timeout: int = 120,
) -> list[Granule]:
    """Query CMR and return sorted, de-duplicated granules."""
    if product not in PRODUCTS:
        raise ValueError(f"Unknown product {product}; choose from {sorted(PRODUCTS)}")
    if not 1 <= page_size <= 2000:
        raise ValueError("CMR page_size must be between 1 and 2000")

    results: dict[str, Granule] = {}
    requested_start = _utc_datetime(start)
    requested_end = _utc_datetime(end)
    if requested_start > requested_end:
        raise ValueError("start must not be after end")
    page_num = 1
    while True:
        params = {
            "collection_concept_id": PRODUCTS[product].concept_id,
            "temporal": f"{start},{end}",
            "page_size": page_size,
            "page_num": page_num,
            "sort_key[]": ["start_date", "producer_granule_id"],
        }
        if bounding_box is not None:
            west, south, east, north = bounding_box
            if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
                raise ValueError(f"Invalid bounding box: {bounding_box}")
            params["bounding_box"] = ",".join(str(value) for value in bounding_box)
        request = Request(
            f"{CMR_GRANULES}?{urlencode(params, doseq=True)}",
            headers={"Accept": "application/json", "User-Agent": "vic-parameter/0.1"},
        )
        with urlopen(request, timeout=timeout) as response:
            payload = json.load(response)
        entries = payload["feed"]["entry"]
        if not entries:
            break
        for entry in entries:
            granule = _parse_entry(product, entry)
            nominal = _nominal_datetime(granule)
            if (
                requested_start <= nominal <= requested_end
                and (tiles is None or granule.tile in tiles)
                and (
                    bounding_box is None
                    or _tile_intersects_latitude(
                        granule.tile, bounding_box[1], bounding_box[3]
                    )
                )
            ):
                results[granule.producer_granule_id] = granule
        if len(entries) < page_size:
            break
        page_num += 1
    return sorted(
        results.values(),
        key=lambda item: (item.year, item.doy, item.tile, item.producer_granule_id),
    )


def write_inventory(
    granules: Iterable[Granule],
    destination: str | Path,
    *,
    query: dict[str, Any],
) -> Path:
    """Atomically write a versioned JSON inventory without overwriting."""
    destination = Path(destination).resolve()
    if destination.exists():
        raise FileExistsError(f"Refusing to overwrite inventory: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    items = list(granules)
    document = {
        "schema_version": 1,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "source": CMR_GRANULES,
        "query": query,
        "count": len(items),
        "expected_bytes": sum(item.size_bytes or 0 for item in items),
        "granules": [asdict(item) for item in items],
    }
    temporary = destination.with_suffix(destination.suffix + ".partial")
    temporary.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n")
    temporary.replace(destination)
    return destination
