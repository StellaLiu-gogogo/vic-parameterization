"""Selection rules for a HydroBASINS/HydroLAKES-constrained topology."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

import numpy as np

from vic_parameter.routing_basins import BasinRecord


@dataclass(frozen=True)
class TopologyChoice:
    candidate_index: int | None
    reason: str


@dataclass(frozen=True)
class CycleRepair:
    downstream: np.ndarray
    repair_code: np.ndarray
    selected_candidate: np.ndarray
    repaired_cycles: int
    unresolved_cycles: int


def directed_cycles(ids: np.ndarray, downstream: np.ndarray) -> list[np.ndarray]:
    """Return every directed cycle longer than a legal self terminal."""
    ids = np.asarray(ids).ravel()
    downstream = np.asarray(downstream).ravel()
    if ids.size != downstream.size or np.unique(ids).size != ids.size:
        raise ValueError("IDs must be unique and match downstream size")
    index = {int(value): position for position, value in enumerate(ids)}
    state = bytearray(ids.size)
    cycles: list[np.ndarray] = []
    for start in range(ids.size):
        if state[start] == 2:
            continue
        path: list[int] = []
        position_in_path: dict[int, int] = {}
        current: int | None = start
        while current is not None and state[current] == 0:
            state[current] = 1
            position_in_path[current] = len(path)
            path.append(current)
            target = index.get(int(downstream[current]))
            if target is None or target == current:
                current = None
            else:
                current = target
        if current is not None and current in position_in_path:
            cycles.append(
                np.asarray(path[position_in_path[current] :], dtype=np.int64)
            )
        for position in path:
            state[position] = 2
    return cycles


def nonself_cycle_nodes(ids: np.ndarray, downstream: np.ndarray) -> list[int]:
    """Return IDs participating in cycles longer than a legal self terminal."""
    ids = np.asarray(ids).ravel()
    return [
        int(ids[position])
        for cycle in directed_cycles(ids, downstream)
        for position in cycle
    ]


def repair_topology_cycles(
    ids: np.ndarray,
    downstream: np.ndarray,
    candidate_targets: np.ndarray,
    candidate_scores: np.ndarray,
) -> CycleRepair:
    """Break coarse cycles using legal native-D8 alternatives.

    Candidate rows must already satisfy active-mask, basin, lake and native-D8
    constraints. Code 1 means a legal alternative was selected; code 2 marks
    the single deterministic break node of a cycle with no acyclic alternative.
    """
    ids = np.asarray(ids).ravel()
    result = np.asarray(downstream).ravel().copy()
    targets = np.asarray(candidate_targets)
    scores = np.asarray(candidate_scores)
    if targets.shape != scores.shape or targets.ndim != 2:
        raise ValueError("candidate targets/scores must be equal 2-D arrays")
    if targets.shape[0] != ids.size or result.size != ids.size:
        raise ValueError("candidate rows must match topology nodes")
    index = {int(value): position for position, value in enumerate(ids)}
    repair = np.zeros(ids.size, dtype=np.int8)
    selected = np.full(ids.size, -1, dtype=np.int8)
    repaired = unresolved = 0

    while True:
        cycles = directed_cycles(ids, result)
        if not cycles:
            break
        for cycle in cycles:
            members = set(int(value) for value in cycle)
            options: list[tuple[float, int, int, int, int]] = []
            for source in cycle:
                for slot, (target_id, score) in enumerate(
                    zip(targets[source], scores[source])
                ):
                    target_id = int(target_id)
                    if target_id <= 0 or target_id == int(result[source]):
                        continue
                    target = index.get(target_id)
                    if target is None or target in members:
                        continue
                    current = target
                    seen: set[int] = set()
                    returns = False
                    while current not in seen:
                        if current in members:
                            returns = True
                            break
                        seen.add(current)
                        next_position = index.get(int(result[current]))
                        if next_position is None or next_position == current:
                            break
                        current = next_position
                    if not returns:
                        # Highest native accumulation first; IDs make ties stable.
                        options.append(
                            (
                                -float(score),
                                int(ids[source]),
                                target_id,
                                int(source),
                                slot,
                            )
                        )
            if options:
                _, _, target_id, source, slot = min(options)
                result[source] = target_id
                repair[source] = 1
                selected[source] = slot
                repaired += 1
            else:
                # Sacrifice the weakest selected native path, not a main stem.
                def selected_strength(source: int) -> tuple[float, int]:
                    matches = targets[source] == result[source]
                    strength = (
                        float(np.max(scores[source][matches]))
                        if matches.any()
                        else float("inf")
                    )
                    return strength, int(ids[source])

                # Only one node is made unresolved, preserving all other edges.
                source = min(
                    (int(value) for value in cycle), key=selected_strength
                )
                result[source] = ids[source]
                repair[source] = 2
                unresolved += 1
    return CycleRepair(result, repair, selected, repaired, unresolved)


def external_lake_unresolved_mask(
    ids: np.ndarray,
    downstream: np.ndarray,
    lake_ids: np.ndarray,
    lake_is_endorheic: np.ndarray,
) -> np.ndarray:
    """Flag external-flow lake cells whose topology never leaves that lake."""
    ids = np.asarray(ids).ravel()
    downstream = np.asarray(downstream).ravel()
    lakes = np.asarray(lake_ids).ravel()
    endo = np.asarray(lake_is_endorheic, dtype=bool).ravel()
    if not (ids.size == downstream.size == lakes.size == endo.size):
        raise ValueError("lake reachability arrays differ in size")
    index = {int(value): position for position, value in enumerate(ids)}
    unresolved = np.zeros(ids.size, dtype=bool)
    for start in np.flatnonzero((lakes > 0) & ~endo):
        lake = lakes[start]
        current = int(start)
        visited = []
        seen = set()
        while True:
            if current in seen:
                unresolved[visited] = True
                break
            seen.add(current)
            visited.append(current)
            target_id = int(downstream[current])
            target = index.get(target_id)
            if target is None or target == current:
                unresolved[visited] = True
                break
            if lakes[target] != lake:
                break
            current = target
    return unresolved


def choose_topology_candidate(
    accumulation: np.ndarray,
    source_basin: np.ndarray,
    target_basin: np.ndarray,
    source_lake: np.ndarray,
    target_lake: np.ndarray,
    crossed_active: np.ndarray,
    trace_status: np.ndarray,
    primary_index: int,
    basins: Mapping[int, BasinRecord],
) -> TopologyChoice:
    """Choose a native-D8 exit while preserving the primary hydrographic unit."""
    valid, primary_lake, record = legal_topology_candidate_mask(
        accumulation,
        source_basin,
        target_basin,
        source_lake,
        crossed_active,
        trace_status,
        primary_index,
        basins,
    )
    arrays = [np.asarray(accumulation), np.asarray(target_lake)]
    if valid.any():
        chosen = int(np.argmax(np.where(valid, arrays[0], -np.inf)))
        if primary_lake > 0:
            reason = (
                "lake_internal_native_d8"
                if int(arrays[1][chosen]) == primary_lake
                else "lake_external_outlet_native_d8"
            )
        else:
            reason = "basin_native_d8"
        return TopologyChoice(chosen, reason)

    if primary_lake > 0:
        if record is not None and record.endorheic:
            return TopologyChoice(None, "endorheic_lake_terminal")
        return TopologyChoice(None, "unresolved_external_lake_no_outlet")
    if record is not None and record.endorheic:
        return TopologyChoice(None, "endorheic_land_terminal")
    if record is not None and (record.coastal or record.next_down == 0):
        return TopologyChoice(None, "coastal_terminal")
    return TopologyChoice(None, "unresolved_no_legal_native_d8")


def legal_topology_candidate_mask(
    accumulation: np.ndarray,
    source_basin: np.ndarray,
    target_basin: np.ndarray,
    source_lake: np.ndarray,
    crossed_active: np.ndarray,
    trace_status: np.ndarray,
    primary_index: int,
    basins: Mapping[int, BasinRecord],
) -> tuple[np.ndarray, int, BasinRecord | None]:
    """Return the complete legal native-D8 candidate set for one coarse cell."""
    arrays = [
        np.asarray(value)
        for value in (
            accumulation,
            source_basin,
            target_basin,
            source_lake,
            crossed_active,
            trace_status,
        )
    ]
    if len({value.size for value in arrays}) != 1:
        raise ValueError("candidate arrays differ in size")
    if not 0 <= primary_index < arrays[0].size:
        raise IndexError("primary_index outside candidate arrays")
    primary_basin = int(arrays[1][primary_index])
    primary_lake = int(arrays[3][primary_index])
    record = basins.get(primary_basin)

    valid = (
        np.isfinite(arrays[0])
        & (arrays[0] >= 0)
        & (arrays[5] == 1)
        & arrays[4].astype(bool)
        & (arrays[1] == primary_basin)
    )
    if primary_lake > 0:
        valid &= arrays[3] == primary_lake
    allowed_targets = [primary_basin]
    if record is not None and record.next_down > 0:
        allowed_targets.append(record.next_down)
    valid &= np.isin(arrays[2], allowed_targets)
    return valid, primary_lake, record
