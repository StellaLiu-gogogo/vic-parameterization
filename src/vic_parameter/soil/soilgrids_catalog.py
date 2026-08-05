"""Deterministic SoilGrids 2.0 layer names for manifest construction."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


SOILGRIDS_WEBDAV_ROOT = "https://files.isric.org/soilgrids/latest/data"
DEPTH_INTERVALS = ("0-5cm", "5-15cm", "15-30cm", "30-60cm", "60-100cm", "100-200cm")
QUANTILES = ("mean", "Q0.05", "Q0.5", "Q0.95")


@dataclass(frozen=True)
class SoilGridsProperty:
    mapped_unit: str
    conventional_unit: str
    divisor: float


PROPERTIES = {
    "sand": SoilGridsProperty("g/kg", "%", 10.0),
    "silt": SoilGridsProperty("g/kg", "%", 10.0),
    "clay": SoilGridsProperty("g/kg", "%", 10.0),
    "bdod": SoilGridsProperty("cg/cm3", "kg/dm3", 100.0),
    "cfvo": SoilGridsProperty("cm3/dm3", "vol%", 10.0),
    "soc": SoilGridsProperty("dg/kg", "g/kg", 10.0),
    "wv003": SoilGridsProperty("1e-3 cm3/cm3", "vol%", 10.0),
    "wv1500": SoilGridsProperty("1e-3 cm3/cm3", "vol%", 10.0),
}


def layer_name(property_name: str, depth: str, quantile: str = "mean") -> str:
    """Return the official SoilGrids layer stem."""
    if property_name not in PROPERTIES:
        raise ValueError(f"Unsupported SoilGrids property: {property_name}")
    if depth not in DEPTH_INTERVALS:
        raise ValueError(f"Unsupported SoilGrids depth: {depth}")
    if quantile not in QUANTILES:
        raise ValueError(f"Unsupported SoilGrids quantile: {quantile}")
    return f"{property_name}_{depth}_{quantile}"


def vrt_url(property_name: str, depth: str, quantile: str = "mean") -> str:
    """Return the anonymous official WebDAV master-VRT URL."""
    stem = layer_name(property_name, depth, quantile)
    return f"{SOILGRIDS_WEBDAV_ROOT}/{property_name}/{stem}.vrt"


def required_layer_manifest(
    properties: tuple[str, ...] = ("sand", "silt", "clay", "bdod"),
    quantiles: tuple[str, ...] = ("mean",),
) -> list[dict[str, object]]:
    """Build a serializable expected-layer manifest without network access."""
    return [
        {
            "property": property_name,
            "depth_interval": depth,
            "quantile": quantile,
            "layer_name": layer_name(property_name, depth, quantile),
            "vrt_url": vrt_url(property_name, depth, quantile),
            "mapped_unit": PROPERTIES[property_name].mapped_unit,
            "conventional_unit": PROPERTIES[property_name].conventional_unit,
            "conversion_divisor": PROPERTIES[property_name].divisor,
        }
        for property_name in properties
        for depth in DEPTH_INTERVALS
        for quantile in quantiles
    ]


def rewrite_master_vrt_for_remote_tiles(
    source: str | Path,
    destination: str | Path,
    property_name: str,
) -> Path:
    """Atomically rewrite only relative tile references in a snapshotted VRT."""
    if property_name not in PROPERTIES:
        raise ValueError(f"Unsupported SoilGrids property: {property_name}")
    source = Path(source).resolve()
    destination = Path(destination).resolve()
    if destination.exists():
        raise FileExistsError(f"Refusing to overwrite VRT: {destination}")
    old = '<SourceFilename relativeToVRT="1">./'
    new = (
        '<SourceFilename relativeToVRT="0">'
        f'/vsicurl/{SOILGRIDS_WEBDAV_ROOT}/{property_name}/'
    )
    text = source.read_text(encoding="utf-8")
    count = text.count(old)
    if count == 0:
        raise ValueError("No relative SoilGrids SourceFilename entries found")
    rewritten = text.replace(old, new)
    if 'SourceFilename relativeToVRT="1"' in rewritten:
        raise ValueError("Unexpected relative SourceFilename remains after rewrite")
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".partial")
    temporary.write_text(rewritten, encoding="utf-8")
    temporary.replace(destination)
    return destination
