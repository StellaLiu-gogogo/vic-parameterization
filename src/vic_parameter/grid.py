"""Canonical grid definitions."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class RegularGrid:
    """A regular geographic grid defined by cell edges."""

    lon_min: float = -180.0
    lon_max: float = 180.0
    lat_min: float = -56.0
    lat_max: float = 84.0
    nlon: int = 4320
    nlat: int = 1680

    @property
    def dlon(self) -> float:
        return (self.lon_max - self.lon_min) / self.nlon

    @property
    def dlat(self) -> float:
        return (self.lat_max - self.lat_min) / self.nlat

    @property
    def lon(self) -> np.ndarray:
        return self.lon_min + (np.arange(self.nlon) + 0.5) * self.dlon

    @property
    def lat(self) -> np.ndarray:
        return self.lat_min + (np.arange(self.nlat) + 0.5) * self.dlat

    @property
    def lon_bounds(self) -> np.ndarray:
        edges = np.linspace(self.lon_min, self.lon_max, self.nlon + 1)
        return np.column_stack((edges[:-1], edges[1:]))

    @property
    def lat_bounds(self) -> np.ndarray:
        edges = np.linspace(self.lat_min, self.lat_max, self.nlat + 1)
        return np.column_stack((edges[:-1], edges[1:]))

    def validate(self) -> None:
        if self.nlon <= 0 or self.nlat <= 0:
            raise ValueError("Grid dimensions must be positive")
        if not self.lon_min < self.lon_max or not self.lat_min < self.lat_max:
            raise ValueError("Grid bounds must increase")
        if not np.isclose(self.dlon, 1 / 12) or not np.isclose(self.dlat, 1 / 12):
            raise ValueError("Canonical VIC grid must have 5 arc-minute cells")


VIC_GLOBAL_5MIN_NOGL = RegularGrid()
