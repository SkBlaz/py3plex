"""Correctness and operation-count oracles for profiled DSL regressions."""

import copy

import networkx as nx
import pytest

from py3plex import config
from py3plex.core.multinet import multi_layer_network
from py3plex.core.nx_compat import _edge_count
from py3plex.dsl import L, Q
from py3plex.dsl.compositional_uq import _network_copy_with_edges, _network_edge_rows
from py3plex.dsl.program.cache import (
    ProgramCache,
    _fingerprint_value,
    graph_fingerprint,
)


def _network(directed=False, multiplex=False):
    net = multi_layer_network(
        directed=directed,
        network_type="multiplex" if multiplex else "multilayer",
        verbose=False,
    )
    net.add_edges(
        [
            {
                "source": "a",
                "target": "b",
                "source_type": "L",
                "target_type": "L",
                "key": "first",
                "weight": 2,
                "nested": {"value": [1]},
            },
            {
                "source": "a",
                "target": "b",
                "source_type": "L",
                "target_type": "L",
                "key": 7,
                "weight": 3,
            },
            {
                "source": "c",
                "target": "a",
                "source_type": "M",
                "target_type": "L",
                "weight": 4,
            },
        ]
    )
    return net


@pytest.mark.parametrize("directed", [False, True])
@pytest.mark.parametrize("multiplex", [False, True])
def test_filtered_fastpath_preserves_edge_keys_data_and_layers(
    monkeypatch, directed, multiplex
):
    net = _network(directed, multiplex)
    query = Q.edges().from_layers(L["L"]).where(src_degree__gt=0)
    monkeypatch.setattr(config, "DSL_FAST_PATH_ENABLED", True)
    fast = query.execute(net, progress=False)
    monkeypatch.setattr(config, "DSL_FAST_PATH_ENABLED", False)
    baseline = query.execute(net, progress=False)
    assert fast.items == baseline.items
    assert len(fast.items) == 3
    assert fast.meta["provenance"]["backend"]["fast_path"] is True
    assert fast.items[0][-1]["nested"] == {"value": [1]}
    if multiplex:
        assert [edge[2] for edge in fast.items[:2]] == ["first", 7]


@pytest.mark.parametrize("target", ["nodes", "edges"])
def test_unfiltered_scan_does_not_build_an_index(monkeypatch, target):
    import py3plex.dsl.fastpath as fastpath

    def unexpected(*args):
        pytest.fail("An unfiltered scan should not construct a fast index")

    monkeypatch.setattr(fastpath, "build_fast_index", unexpected)
    result = getattr(Q, target)().execute(_network(), progress=False)
    assert result.items
    assert result.meta["provenance"]["backend"]["fast_path"] is False


def test_layer_filter_only_does_not_compute_degrees(monkeypatch):
    net = _network()

    def unexpected(*args):
        pytest.fail("Layer-only selection should not evaluate degrees")

    monkeypatch.setattr(net.core_network, "degree", unexpected)
    result = Q.nodes().from_layers(L["L"]).execute(net, progress=False)
    assert result.items == [("a", "L"), ("b", "L")]
    assert result.meta["provenance"]["backend"]["fast_path"] is True


def test_layer_degree_filter_only_reads_selected_replicas(monkeypatch):
    net = _network()
    degree = net.core_network.degree
    reads = []

    def recorded(node):
        reads.append(node)
        return degree(node)

    monkeypatch.setattr(net.core_network, "degree", recorded)
    result = (
        Q.nodes().from_layers(L["L"]).where(degree__gt=0).execute(net, progress=False)
    )
    assert result.items == [("a", "L"), ("b", "L")]
    assert reads == result.items


def test_fast_edge_count_preserves_custom_overrides():
    class CustomGraph(nx.MultiGraph):
        def number_of_edges(self):
            return 42

    graph = nx.MultiGraph()
    graph.number_of_edges = lambda: 17
    assert _edge_count(graph) == 17
    assert _edge_count(CustomGraph()) == 42


@pytest.mark.parametrize("kind", [nx.Graph, nx.DiGraph, nx.MultiGraph, nx.MultiDiGraph])
def test_fast_edge_count_handles_parallel_arcs_loops_and_direct_edits(kind):
    graph = kind()
    graph.add_edges_from([("a", "b"), ("b", "a"), ("a", "a"), ("b", "b")])
    assert _edge_count(graph) == graph.number_of_edges()
    graph.add_edge("a", "a")
    graph.remove_edge("b", "a")
    assert _edge_count(graph) == graph.number_of_edges()


def test_fingerprint_batching_preserves_exact_hash_and_bounds_json_calls(monkeypatch):
    import py3plex.dsl.program.cache as cache

    graph = nx.MultiDiGraph()
    for i in range(700):
        graph.add_edge(
            i, i + 1, key=f"channel-{i}", details={"value": [i, "\u00e4", None]}
        )
    reference = (
        "MultiDiGraph",
        True,
        None,
        None,
        None,
        None,
        None,
        graph.graph,
        list(graph.nodes(data=True)),
        list(graph.edges(keys=True, data=True)),
        [],
    )
    expected = _fingerprint_value(reference)
    original = cache.json.dumps
    calls = []

    def dumps(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(cache.json, "dumps", dumps)
    assert graph_fingerprint(graph) == expected
    assert len(calls) < 100
    graph.edges[0, 1, "channel-0"]["details"]["value"].append(True)
    assert graph_fingerprint(graph) != expected


def test_pagerank_auto_avoids_hashing_and_explicit_cache_still_invalidates(monkeypatch):
    import py3plex.dsl.program.cache as cache_module

    cache = ProgramCache()
    monkeypatch.setattr(cache_module, "_global_cache", cache)
    net = _network(directed=True)
    program = Q.nodes().compute("pagerank").compile()
    original = cache_module.graph_fingerprint

    def unexpected(*args):
        pytest.fail("Automatic PageRank should not pay a graph-content hash")

    monkeypatch.setattr(cache_module, "graph_fingerprint", unexpected)
    automatic = program.execute(net, seed=0, progress=False)
    disabled = program.execute(net, seed=0, progress=False, cache_policy="disabled")
    assert automatic.attributes == disabled.attributes
    assert cache.size() == 0
    monkeypatch.setattr(cache_module, "graph_fingerprint", original)
    program.execute(net, seed=0, progress=False, cache_policy="enabled")
    program.execute(net, seed=0, progress=False, cache_policy="enabled")
    assert cache.statistics()["hits"] == 1
    net.core_network.add_edge(("b", "L"), ("c", "M"), weight=5)
    changed = program.execute(net, seed=0, progress=False, cache_policy="enabled")
    reference = program.execute(net, seed=0, progress=False, cache_policy="disabled")
    assert changed.attributes == reference.attributes
    assert changed.attributes != automatic.attributes


@pytest.mark.parametrize("stage", ["compute", "get_items"])
def test_stage_timers_include_their_work_without_overlapping_later_stages(
    monkeypatch, stage
):
    import py3plex.dsl.executor as executor
    import py3plex.dsl.fastpath as fastpath

    clock = [0.0]
    monkeypatch.setattr(executor.time, "monotonic", lambda: clock[0])
    if stage == "compute":
        original = executor._compute_measure_with_uncertainty
        module, name = executor, "_compute_measure_with_uncertainty"
        query = Q.nodes().compute("degree").limit(1)
    else:
        original = fastpath.build_fast_index
        module, name = fastpath, "build_fast_index"
        query = Q.nodes().where(degree__gt=0)

    def delayed(*args, **kwargs):
        result = original(*args, **kwargs)
        clock[0] += 5.0
        return result

    monkeypatch.setattr(module, name, delayed)
    result = query.execute(_network(), progress=False)
    timings = result.meta["provenance"]["performance"]
    assert timings[stage] == 5000.0
    assert timings["group_aggregate"] == 0.0
    assert timings["limit"] == 0.0


@pytest.mark.parametrize("directed", [False, True])
def test_resampled_wrapper_matches_old_copy_and_isolates_nested_state(directed):
    net = _network(directed)
    net.add_nodes([{"source": "isolated", "type": "L", "nested": {"value": [1]}}])
    net.core_network.graph["nested"] = {"value": [2]}
    rows = _network_edge_rows(net)[:1] * 2
    reference = copy.deepcopy(net)
    reference._unfreeze()
    reference.core_network.remove_edges_from(
        list(reference.core_network.edges(keys=True))
    )
    for source, target, attrs in rows:
        reference.core_network.add_edge(source, target, **copy.deepcopy(attrs))
    reference._bump_version()
    actual = _network_copy_with_edges(net, rows)
    assert list(actual.core_network.nodes(data=True)) == list(
        reference.core_network.nodes(data=True)
    )
    assert list(actual.core_network.edges(keys=True, data=True)) == list(
        reference.core_network.edges(keys=True, data=True)
    )
    assert actual.network_version == reference.network_version
    assert actual.core_network.graph == reference.core_network.graph
    actual.core_network.nodes[("isolated", "L")]["nested"]["value"].append(3)
    actual.core_network.graph["nested"]["value"].append(3)
    first, second = list(actual.core_network.edges(keys=True))
    actual.core_network.edges[first]["nested"]["value"].append(3)
    assert net.core_network.nodes[("isolated", "L")]["nested"]["value"] == [1]
    assert net.core_network.graph["nested"]["value"] == [2]
    assert actual.core_network.edges[second]["nested"]["value"] == [1]
    assert rows[0][2]["nested"]["value"] == [1]


def test_resampling_preserves_custom_graph_state_with_conservative_copy():
    graph = nx.MultiGraph()
    graph.custom_state = {"value": [1]}
    graph.add_edge("a", "b", weight=2)
    result = _network_copy_with_edges(graph, [])
    assert result.custom_state == graph.custom_state
    result.custom_state["value"].append(2)
    assert graph.custom_state == {"value": [1]}
    assert result.number_of_edges() == 0
    assert graph.number_of_edges() == 1


def test_resampling_does_not_deepcopy_edges_that_are_discarded():
    class HeavyEdge:
        def __deepcopy__(self, memo):
            pytest.fail("Discarded edge data must not be deep-copied")

    graph = nx.MultiGraph()
    graph.add_edge("a", "b", heavy=HeavyEdge())
    graph.graph["self"] = graph
    result = _network_copy_with_edges(graph, [])
    assert list(result) == ["a", "b"]
    assert result.number_of_edges() == 0
    assert result.graph["self"] is result


@pytest.mark.parametrize("uq", [False, True])
def test_louvain_dsl_executes_partition_and_seed_ensemble(uq):
    from py3plex.algorithms.community_detection.multilayer_modularity import (
        louvain_multilayer,
    )

    net = _network()
    query = Q.nodes().community(
        method="louvain", gamma=1.2, omega=0.4, max_iter=5, random_state=0
    )
    if uq:
        query.uq(method="seed", n_samples=3, seed=0)
    result = query.execute(net, progress=False)
    partition = net.get_partition_by_name("default")
    assert set(partition) == set(net.core_network)
    assert set(result.items) == set(partition)
    if uq:
        assert result.meta["partition_uq"].n_samples == 3
    else:
        expected = louvain_multilayer(
            net, gamma=1.2, omega=0.4, max_iter=5, random_state=0
        )
        assert partition == expected
