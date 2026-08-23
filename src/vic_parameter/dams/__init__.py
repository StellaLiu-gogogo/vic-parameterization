"""Dam and reservoir parameters for the VIC-WUR ``DAMS`` plugin.

The pipeline has three stages, one module each:

``selection``
    GDW v1.0 reservoir records -> a tiered, per-grid-cell dam table.
``service``
    Downstream service networks derived from the routing grid and a naturalised
    discharge climatology.
``writer``
    The ``dam_class``-indexed NetCDF the plugin reads, plus its audit.

The plugin contract is documented in :mod:`vic_parameter.dams.writer`.
"""

from vic_parameter.dams.selection import (
    DamTier,
    TIERS_V1,
    merge_records_per_cell,
    quality_number,
    resolve_build_year,
    select_records,
)
from vic_parameter.dams.service import (
    ServiceNetwork,
    build_downstream_index,
    trace_service_network,
)

__all__ = [
    "DamTier",
    "TIERS_V1",
    "ServiceNetwork",
    "build_downstream_index",
    "merge_records_per_cell",
    "quality_number",
    "resolve_build_year",
    "select_records",
    "trace_service_network",
]
