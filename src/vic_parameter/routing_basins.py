"""Pure functions for basin-constrained fine-to-coarse routing.

The functions in this module deliberately do not read HydroBASINS files.  They
operate on a small, explicit data contract so that topology can be tested
before a global vector/raster implementation is attempted.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Mapping

import numpy as np


class TerminalClass(str, Enum):
    """Scientifically distinct reasons for retaining a coarse self-link."""

    NOT_TERMINAL = "not_terminal"
    COAST = "coast"
    ENDOREIC = "endorheic"
    LAKE = "lake"
    UNRESOLVED = "unresolved"


@dataclass(frozen=True)
class BasinRecord:
    """Minimal HydroBASINS attributes needed by the routing algorithm."""

    basin_id: int
    next_down: int
    endorheic: bool = False
    coastal: bool = False


def validate_basin_graph(records: Mapping[int, BasinRecord]) -> None:
    """Validate IDs, downstream references and absence of directed cycles."""
    for key, record in records.items():
        if key <= 0 or record.basin_id != key:
            raise ValueError("basin keys and basin_id must be identical and positive")
        if record.next_down < 0:
            raise ValueError("next_down must be zero or a positive basin ID")
        if record.next_down and record.next_down not in records:
            raise ValueError(f"missing NEXT_DOWN basin {record.next_down}")

    for start in records:
        visited: set[int] = set()
        current = start
        while current:
            if current in visited:
                raise ValueError(f"cycle in basin graph from {start}")
            visited.add(current)
            current = records[current].next_down


def is_downstream_transition(
    source_basin: int,
    target_basin: int,
    records: Mapping[int, BasinRecord],
    *,
    max_hops: int = 1,
) -> bool:
    """Return whether target is source or within ``max_hops`` downstream."""
    if max_hops < 0:
        raise ValueError("max_hops must be non-negative")
    if source_basin <= 0 or target_basin <= 0:
        return False
    current = source_basin
    for _ in range(max_hops + 1):
        if current == target_basin:
            return True
        record = records.get(current)
        if record is None:
            return False
        current = record.next_down
        if current == 0:
            return False
    return False


def classify_terminal(
    basin_id: int,
    records: Mapping[int, BasinRecord],
    *,
    lake_id: int = 0,
) -> TerminalClass:
    """Classify an observed native terminal without silently repairing it."""
    if lake_id > 0:
        return TerminalClass.LAKE
    record = records.get(basin_id)
    if record is None:
        return TerminalClass.UNRESOLVED
    if record.endorheic:
        return TerminalClass.ENDOREIC
    if record.coastal or record.next_down == 0:
        return TerminalClass.COAST
    return TerminalClass.UNRESOLVED


def choose_basin_constrained_anchor(
    accumulation: np.ndarray,
    basin_ids: np.ndarray,
    target_basin_ids: np.ndarray,
    crossed_active: np.ndarray,
    records: Mapping[int, BasinRecord],
    *,
    max_downstream_hops: int = 1,
) -> int | None:
    """Choose the highest-ACC candidate with a hydrologically valid exit.

    Inputs are flattened candidates from one coarse cell after tracing each
    valid non-zero-D8 fine pixel to the first new coarse cell.  Candidates must
    cross into an active VIC cell and their source-to-target basin transition
    must follow HydroBASINS ``NEXT_DOWN`` (or remain inside the same basin).
    """
    arrays = [
        np.asarray(accumulation),
        np.asarray(basin_ids),
        np.asarray(target_basin_ids),
        np.asarray(crossed_active),
    ]
    if any(array.ndim != 1 for array in arrays):
        raise ValueError("candidate arrays must be one-dimensional")
    if len({array.size for array in arrays}) != 1:
        raise ValueError("candidate arrays must have equal length")
    valid = np.isfinite(arrays[0]) & (arrays[0] >= 0) & arrays[3].astype(bool)
    valid &= np.fromiter(
        (
            is_downstream_transition(
                int(source),
                int(target),
                records,
                max_hops=max_downstream_hops,
            )
            for source, target in zip(arrays[1], arrays[2], strict=True)
        ),
        dtype=bool,
        count=arrays[0].size,
    )
    if not valid.any():
        return None
    comparable = np.where(valid, arrays[0], -np.inf)
    return int(np.argmax(comparable))
