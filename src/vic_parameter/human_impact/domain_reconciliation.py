"""Reconcile MODIS terrestrial composition with the canonical VIC domain."""

from __future__ import annotations

import numpy as np
from scipy.spatial import cKDTree


def normalize_composition(values: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Normalize class fractions and return cells with positive support."""
    clean = np.nan_to_num(values, nan=0.0).astype(np.float32, copy=False)
    total = clean.sum(axis=0, dtype=np.float64)
    normalized = np.zeros_like(clean)
    np.divide(clean, total, out=normalized, where=total > 0)
    return normalized, total > 0


def unit_sphere_coordinates(lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
    """Convert paired latitude/longitude coordinates to unit-sphere xyz."""
    lat_r = np.deg2rad(lat)
    lon_r = np.deg2rad(lon)
    cos_lat = np.cos(lat_r)
    return np.column_stack((cos_lat * np.cos(lon_r), cos_lat * np.sin(lon_r), np.sin(lat_r)))


def nearest_composition(
    composition: np.ndarray,
    donor_mask: np.ndarray,
    target_mask: np.ndarray,
    lat: np.ndarray,
    lon: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Sample the nearest donor composition using great-circle geometry."""
    donor_y, donor_x = np.nonzero(donor_mask)
    target_y, target_x = np.nonzero(target_mask)
    if donor_y.size == 0:
        raise ValueError("no terrestrial composition donors available")
    donor_xyz = unit_sphere_coordinates(lat[donor_y], lon[donor_x])
    target_xyz = unit_sphere_coordinates(lat[target_y], lon[target_x])
    chord, index = cKDTree(donor_xyz).query(target_xyz, workers=-1)
    sampled = composition[:, donor_y[index], donor_x[index]]
    angle = 2.0 * np.arcsin(np.minimum(chord / 2.0, 1.0))
    return sampled, angle * 6371.0088


def compose_gap_cells(natural: np.ndarray, crop: np.ndarray) -> np.ndarray:
    """Combine normalized natural composition with prescribed crop fractions."""
    natural_norm, support = normalize_composition(natural)
    if not np.all(support):
        raise ValueError("gap-cell natural composition has zero support")
    crop_clean = np.nan_to_num(crop, nan=0.0).astype(np.float32, copy=False)
    crop_total = crop_clean.sum(axis=0, dtype=np.float64)
    if np.any(crop_clean < 0) or np.any(crop_total > 1.0 + 2e-6):
        raise ValueError("invalid crop fractions in gap cells")
    result = np.zeros((16, natural.shape[1]), dtype=np.float32)
    residual = np.maximum(0.0, 1.0 - crop_total).astype(np.float32)
    # Natural VIC14 slots excluding crop class 12 map around the three crop slots.
    result[:11] = natural_norm[:11] * residual
    result[12] = natural_norm[11] * residual
    result[15] = natural_norm[12] * residual
    result[11] = crop_clean[0]
    result[13] = crop_clean[1]
    result[14] = crop_clean[2]
    return result
