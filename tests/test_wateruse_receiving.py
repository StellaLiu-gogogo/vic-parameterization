"""Unit tests for the water-use receiving network on small synthetic grids."""

from __future__ import annotations

import numpy as np
import pytest

from vic_parameter.wateruse_receiving import (
    NO_DOWNSTREAM,
    ReceivingConfig,
    add_delta_outlet_links,
    assemble_fields,
    basin_terminal,
    candidate_links,
    flow_order_and_accumulation,
    great_circle_km,
    routing_graph_from_fields,
    select_top_sources,
)
from vic_parameter.wateruse_receiving_qa import (
    check_network,
    links_from_fields,
    vic_ordering_feasible,
)


def make_graph(ny, nx, downstream_id, cell_id=None, area=None, lat=None, lon=None):
    if cell_id is None:
        cell_id = np.arange(1, ny * nx + 1, dtype=float).reshape(ny, nx)
    if area is None:
        area = np.ones((ny, nx))
    if lat is None:
        lat = np.linspace(0.0, (ny - 1) / 12.0, ny)
    if lon is None:
        lon = np.linspace(-180.0 + 1 / 24, -180.0 + 1 / 24 + (nx - 1) / 12.0, nx)
    return routing_graph_from_fields(cell_id, np.asarray(downstream_id, float), area, lat, lon)


def two_parallel_rivers(nx=8):
    """Row 0 and row 1 each drain eastwards; the two rows never connect."""
    ny = 2
    cell_id = np.arange(1, ny * nx + 1, dtype=float).reshape(ny, nx)
    ds = np.zeros((ny, nx))
    for r in range(ny):
        for c in range(nx):
            ds[r, c] = cell_id[r, c + 1] if c + 1 < nx else 0.0
    return cell_id, ds


class TestFlowOrder:
    def test_ford_strictly_increases_downstream(self):
        cell_id, ds = two_parallel_rivers()
        g = make_graph(2, 8, ds, cell_id)
        ford, acc = flow_order_and_accumulation(g)
        has_ds = g.downstream != NO_DOWNSTREAM
        src = np.nonzero(has_ds)[0]
        assert np.all(ford[g.downstream[src]] > ford[src])

    def test_accumulation_sums_upstream_area(self):
        cell_id, ds = two_parallel_rivers(nx=5)
        g = make_graph(2, 5, ds, cell_id)
        _, acc = flow_order_and_accumulation(g)
        # last cell of each row accumulates the whole row
        assert acc.reshape(2, 5)[0, -1] == pytest.approx(5.0)
        assert acc.reshape(2, 5)[1, -1] == pytest.approx(5.0)

    def test_cycle_is_rejected(self):
        cell_id = np.array([[1.0, 2.0]])
        ds = np.array([[2.0, 1.0]])  # 1 -> 2 -> 1
        g = make_graph(1, 2, ds, cell_id)
        with pytest.raises(ValueError, match="not acyclic"):
            flow_order_and_accumulation(g)


class TestGeometry:
    def test_great_circle_zero_distance(self):
        d = great_circle_km(np.array([10.0]), np.array([20.0]), np.array([10.0]), np.array([20.0]))
        assert d[0] == pytest.approx(0.0, abs=1e-9)

    def test_dateline_neighbours_are_close(self):
        # columns 0 and nx-1 are physically adjacent across the dateline
        nx = 4320
        lon = -180.0 + (np.arange(nx) + 0.5) * (360.0 / nx)
        d = great_circle_km(np.array([0.0]), lon[[0]], np.array([0.0]), lon[[nx - 1]])
        assert d[0] < 20.0

    def test_search_window_wraps_longitude(self):
        nx = 6
        cell_id = np.arange(1, nx + 1, dtype=float).reshape(1, nx)
        ds = np.zeros((1, nx))  # all terminal, no hydraulic connection anywhere
        area = np.ones((1, nx))
        area[0, 0] = 1000.0  # column 0 is the big river
        lon = -180.0 + (np.arange(nx) + 0.5) * (360.0 / nx)
        g = make_graph(1, nx, ds, cell_id, area, lat=np.array([0.0]), lon=lon)
        ford, acc = flow_order_and_accumulation(g)
        cfg = ReceivingConfig(search_radius=1, max_distance_km=1e6, min_area_ratio=5.0)
        dem, sup, _, _ = candidate_links(g, ford, acc, cfg)
        # the last column must be able to reach column 0 across the dateline
        assert (nx - 1) in dem[sup == 0]


class TestLinkRules:
    def test_directly_connected_pairs_are_excluded(self):
        cell_id, ds = two_parallel_rivers(nx=6)
        area = np.ones((2, 6))
        g = make_graph(2, 6, ds, cell_id, area)
        ford, acc = flow_order_and_accumulation(g)
        cfg = ReceivingConfig(search_radius=1, max_distance_km=1e6, min_area_ratio=1.0)
        dem, sup, _, _ = candidate_links(g, ford, acc, cfg)
        # no emitted link may lie along a flow path
        for d, s in zip(dem, sup):
            assert g.downstream[d] != s
            assert g.downstream[s] != d

    def test_potential_guarantees_dag(self):
        rng = np.random.default_rng(0)
        ny, nx = 12, 12
        cell_id = np.arange(1, ny * nx + 1, dtype=float).reshape(ny, nx)
        ds = np.zeros((ny, nx))
        for r in range(ny):
            for c in range(nx):
                ds[r, c] = cell_id[r, c + 1] if c + 1 < nx else 0.0
        area = rng.uniform(1.0, 10.0, size=(ny, nx))
        g = make_graph(ny, nx, ds, cell_id, area)
        ford, acc = flow_order_and_accumulation(g)
        cfg = ReceivingConfig(search_radius=3, max_distance_km=1e6, min_area_ratio=1.5, max_sources=5)
        dem, sup, dist, sacc = candidate_links(g, ford, acc, cfg)
        dem, sup = select_top_sources(dem, sup, dist, sacc, cfg.max_sources)
        feasible, n_ordered, _ = vic_ordering_feasible(g, dem, sup)
        assert feasible
        assert n_ordered == int(g.active.sum())

    def test_max_sources_is_respected(self):
        ny, nx = 8, 8
        cell_id = np.arange(1, ny * nx + 1, dtype=float).reshape(ny, nx)
        ds = np.zeros((ny, nx))
        area = np.arange(1, ny * nx + 1, dtype=float).reshape(ny, nx) * 100.0
        g = make_graph(ny, nx, ds, cell_id, area)
        ford, acc = flow_order_and_accumulation(g)
        cfg = ReceivingConfig(search_radius=3, max_distance_km=1e6, min_area_ratio=1.0, max_sources=2)
        dem, sup, dist, sacc = candidate_links(g, ford, acc, cfg)
        dem, sup = select_top_sources(dem, sup, dist, sacc, cfg.max_sources)
        _, counts = np.unique(dem, return_counts=True)
        assert counts.max() <= 2


class TestAssembleAndCheck:
    def _build(self, max_sources=3):
        ny, nx = 6, 10
        cell_id = np.arange(1, ny * nx + 1, dtype=float).reshape(ny, nx)
        ds = np.zeros((ny, nx))
        for r in range(ny):
            for c in range(nx):
                ds[r, c] = cell_id[r, c + 1] if c + 1 < nx else 0.0
        area = np.ones((ny, nx))
        area[0, :] = 50.0  # row 0 is a large river
        g = make_graph(ny, nx, ds, cell_id, area)
        ford, acc = flow_order_and_accumulation(g)
        cfg = ReceivingConfig(search_radius=2, max_distance_km=1e6, min_area_ratio=2.0, max_sources=max_sources)
        dem, sup, dist, sacc = candidate_links(g, ford, acc, cfg)
        dem, sup = select_top_sources(dem, sup, dist, sacc, cfg.max_sources)
        return g, dem, sup, assemble_fields(g, dem, sup, cfg.max_sources)

    def test_roundtrip_preserves_links(self):
        g, dem, sup, fields = self._build()
        rd, rs = links_from_fields(g, fields["receiving"], fields["receiving_id"])
        original = set(zip(dem.tolist(), sup.tolist()))
        recovered = set(zip(rd.tolist(), rs.tolist()))
        assert original == recovered

    def test_nreceiving_counts_demanders_not_sources(self):
        g, dem, sup, fields = self._build()
        expected = np.zeros(g.cell_id.size, dtype=np.int64)
        np.add.at(expected, sup, 1)
        stored = fields["Nreceiving"].ravel()
        assert np.array_equal(stored[g.active], expected[g.active])

    def test_full_check_passes(self):
        g, _, _, fields = self._build()
        summary = check_network(g, fields)
        assert summary["passed"], summary
        assert summary["self_links"] == 0
        assert summary["n_links_dropped_by_vic"] == 0

    def test_check_detects_broken_nreceiving(self):
        g, _, _, fields = self._build()
        fields["Nreceiving"][0, 0] = 99
        summary = check_network(g, fields)
        assert not summary["passed"]
        assert summary["nreceiving_mismatch_cells"] > 0

    def test_check_detects_cycle(self):
        """A hand-made link that violates the potential must be rejected."""
        ny, nx = 1, 4
        cell_id = np.arange(1, nx + 1, dtype=float).reshape(ny, nx)
        ds = np.array([[2.0, 3.0, 4.0, 0.0]])
        g = make_graph(ny, nx, ds, cell_id)
        # cell 3 (index 2) draws from cell 1 (index 0), which is upstream of it
        dem = np.array([2], dtype=np.int64)
        sup = np.array([0], dtype=np.int64)
        feasible, n_ordered, _ = vic_ordering_feasible(g, dem, sup)
        assert not feasible
        assert n_ordered < int(g.active.sum())


class TestDeltaOutlet:
    def test_basin_terminal_resolves_outlet(self):
        cell_id, ds = two_parallel_rivers(nx=5)
        g = make_graph(2, 5, ds, cell_id)
        term = basin_terminal(g)
        assert term.reshape(2, 5)[0, 0] == 4
        assert term.reshape(2, 5)[1, 0] == 9

    def test_delta_links_point_to_outlet_and_stay_acyclic(self):
        cell_id, ds = two_parallel_rivers(nx=6)
        g = make_graph(2, 6, ds, cell_id)
        ford, _ = flow_order_and_accumulation(g)
        delta = np.zeros((2, 6), dtype=bool)
        delta[0, 4] = True  # near the mouth of row 0
        empty = np.zeros(0, dtype=np.int64)
        dem, sup = add_delta_outlet_links(g, ford, delta, empty, empty)
        assert dem.size == 1
        assert sup[0] == 5  # outlet of row 0
        feasible, _, _ = vic_ordering_feasible(g, dem, sup)
        assert feasible


class TestDecomposition:
    def test_cap_blocks_runaway_merge(self):
        from vic_parameter.wateruse_decomposition import merge_basins_with_cap

        sizes = np.array([40, 40, 40], dtype=np.int64)
        a = np.array([0, 1], dtype=np.int64)
        b = np.array([1, 2], dtype=np.int64)
        labels, accepted = merge_basins_with_cap((a, b), sizes, np.array([2.0, 1.0]), cap=80)
        assert accepted[0]  # 40+40 fits
        assert not accepted[1]  # 80+40 would exceed the cap
        assert labels[0] == labels[1] != labels[2]

    def test_within_basin_links_are_free(self):
        from vic_parameter.wateruse_decomposition import merge_basins_with_cap

        sizes = np.array([100, 10], dtype=np.int64)
        a = np.array([0, 0], dtype=np.int64)
        b = np.array([0, 0], dtype=np.int64)
        _, accepted = merge_basins_with_cap((a, b), sizes, np.array([1.0, 1.0]), cap=1)
        assert accepted.all()

    def test_priority_order_decides_who_gets_the_budget(self):
        from vic_parameter.wateruse_decomposition import merge_basins_with_cap

        sizes = np.array([30, 30, 30], dtype=np.int64)
        a = np.array([0, 0], dtype=np.int64)
        b = np.array([1, 2], dtype=np.int64)
        _, accepted = merge_basins_with_cap((a, b), sizes, np.array([1.0, 5.0]), cap=60)
        assert accepted[1] and not accepted[0]  # higher priority link wins

    def test_packing_balances_and_never_splits_a_component(self):
        from vic_parameter.wateruse_decomposition import pack_components

        sizes = np.array([100, 90, 80, 70, 10], dtype=np.int64)
        groups = pack_components(sizes, 2)
        assert groups.shape == sizes.shape
        load = np.bincount(groups, weights=sizes)
        assert abs(load[0] - load[1]) <= 30

    def test_build_decomposition_keeps_links_inside_groups(self):
        from vic_parameter.wateruse_decomposition import build_decomposition

        ny, nx = 4, 6
        basin_map = np.repeat(np.arange(ny), nx).reshape(ny, nx)  # one basin per row
        active = np.ones((ny, nx), dtype=bool)
        dem = np.array([0, nx], dtype=np.int64)  # row0 -> row1 cross-basin link
        sup = np.array([nx, 2 * nx], dtype=np.int64)
        out = build_decomposition(
            basin_map, active, dem, sup, priority=np.array([2.0, 1.0]), n_groups=2, cap=100
        )
        grp = out["group_field"].ravel()
        kept = out["accepted"]
        assert np.all(grp[dem[kept]] == grp[sup[kept]])
        assert out["summary"]["empty_groups"] == 0


class TestDeltaAggregation:
    def test_majority_vote_picks_modal_value(self):
        from vic_parameter.wateruse_delta import aggregate_majority

        data = np.array([[3, 3], [3, 7]], dtype=np.int32)
        mask = np.zeros((2, 2), dtype=bool)
        out = aggregate_majority(data, mask, 2, 2)
        assert out[0, 0] == 3

    def test_more_than_half_nodata_gives_fill(self):
        from vic_parameter.wateruse_delta import aggregate_majority

        data = np.array([[3, 0], [0, 0]], dtype=np.int32)
        mask = data == 0
        assert aggregate_majority(data, mask, 2, 2)[0, 0] == -1

    def test_exactly_half_nodata_is_kept(self):
        from vic_parameter.wateruse_delta import aggregate_majority

        data = np.array([[5, 5], [0, 0]], dtype=np.int32)
        mask = data == 0
        assert aggregate_majority(data, mask, 2, 2)[0, 0] == 5

    def test_ties_resolve_to_smallest_id(self):
        from vic_parameter.wateruse_delta import aggregate_majority

        data = np.array([[9, 9], [4, 4]], dtype=np.int32)
        mask = np.zeros((2, 2), dtype=bool)
        assert aggregate_majority(data, mask, 2, 2)[0, 0] == 4

    def test_zero_is_treated_as_nodata(self):
        from vic_parameter.wateruse_delta import tessler_to_5min

        raw = np.array([[0, 0], [0, 0]], dtype=np.uint8)
        assert tessler_to_5min(raw)[0, 0] == -1

    def test_clip_selects_matching_rows(self):
        from vic_parameter.wateruse_delta import clip_to_domain

        field = np.arange(12).reshape(4, 3)
        src_lat = np.array([3.0, 2.0, 1.0, 0.0])
        out = clip_to_domain(field, src_lat, np.array([2.0, 1.0]))
        assert np.array_equal(out, field[1:3])

    def test_clip_rejects_grid_mismatch(self):
        from vic_parameter.wateruse_delta import clip_to_domain

        with pytest.raises(ValueError):
            clip_to_domain(np.zeros((2, 2)), np.array([1.0, 0.0]), np.array([5.0]))
