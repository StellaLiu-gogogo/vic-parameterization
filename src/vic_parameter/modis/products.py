"""Pinned MODIS Collection 6.1 identities."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Product:
    short_name: str
    concept_id: str
    cadence: str


PRODUCTS: dict[str, Product] = {
    "MCD12Q1": Product("MCD12Q1", "C2484079608-LPCLOUD", "annual"),
    "MCD15A2H": Product("MCD15A2H", "C2222147000-LPCLOUD", "8-day"),
    "MCD43A3": Product("MCD43A3", "C2278860820-LPCLOUD", "daily"),
    "MOD13A1": Product("MOD13A1", "C2565788901-LPCLOUD", "16-day"),
}
