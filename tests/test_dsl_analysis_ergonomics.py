"""Regression tests for layer analysis, result filters, and report exports."""

import copy
import logging

import networkx as nx
import numpy as np
import pytest

from py3plex.core.multinet import multi_layer_network
from py3plex.dsl import L, Param, Q, dsl_operator, unregister_operator
from py3plex.dsl.errors import DslExecutionError
from py3plex.dsl.result import QueryResult
from py3plex.dsl.serializer import deserialize_query, serialize_query


@pytest.fixture
def network():
    net = multi_layer_network(directed=True)
    net.add_nodes(
        [
            {"source": node, "type": layer}
            for layer in ("a", "b")
            for node in (1, "1", "x", "isolated")
        ]
    )
    net.add_edges(
        [
            {
                "source": 1,
                "target": "x",
                "source_type": "a",
                "target_type": "a",
                "weight": 2,
            },
            {
                "source": 1,
                "target": "x",
                "source_type": "a",
                "target_type": "a",
                "weight": 4,
            },
            {
                "source": "x",
                "target": "1",
                "source_type": "a",
                "target_type": "a",
                "weight": 1,
            },
            {
                "source": 1,
                "target": "x",
                "source_type": "b",
                "target_type": "b",
                "weight": 10,
            },
            {
                "source": "1",
                "target": "x",
                "source_type": "b",
                "target_type": "b",
                "weight": 3,
            },
            {
                "source": 1,
                "target": 1,
                "source_type": "a",
                "target_type": "b",
                "weight": 100,
            },
        ]
    )
    return net


@pytest.mark.parametrize("uq", [False, True])
def test_global_communities_respect_selected_layers(network, monkeypatch, uq):
    from py3plex.dsl import community_uq

    observed = []
    assert network.capabilities().layer_count == 2
    cached_adjacency = network.get_supra_adjacency_matrix()

    def detect(net, **kwargs):
        assert net.capabilities().layer_count == 1
        assert net.numeric_core_network is None
        observed.append({n[1] for n in net.core_network})
        return dict.fromkeys(net.core_network, 0)

    monkeypatch.setattr(community_uq, "_get_community_function", lambda method: detect)
    query = Q.nodes().from_layers(L["a"]).community(method="louvain")
    if uq:
        query.uq(method="seed", n_samples=3, seed=0)
    result = query.execute(network, progress=False)
    assert result.items
    assert observed and all(layers == {"a"} for layers in observed)
    assert network.capabilities().layer_count == 2
    assert network.numeric_core_network is cached_adjacency


def test_parameterized_operator_and_having(network):
    @dsl_operator("ergonomics_score")
    def score(context, scale=1):
        assert context.params["scale"] == scale
        return {node: scale * i for i, node in enumerate(context.current_nodes)}

    try:
        query = (
            Q.nodes()
            .compute("ergonomics_score", alias="score", scale=Param.int("scale"))
            .having(score__gte=Param.int("minimum"))
            .order_by("-score")
            .limit(2)
        )
        ast = query.to_ast()
        restored = deserialize_query(serialize_query(ast))
        assert (
            restored.select.compute[0].operator_params
            == ast.select.compute[0].operator_params
        )
        result = query.execute(network, scale=2, minimum=10, progress=False)
        assert [result.attributes["score"][n] for n in result.items] == [14, 12]
        assert query.to_ast() == ast
        assert all(
            "score" not in data for _, data in network.core_network.nodes(data=True)
        )
    finally:
        unregister_operator("ergonomics_score")


def test_filter_expr_uses_computed_values(network):
    result = (
        Q.nodes()
        .compute("layer_centrality", measure="degree_centrality", alias="score")
        .filter_expr("score > 0.5")
        .execute(network, progress=False)
    )
    assert result.items
    assert all(result.attributes["score"][n] > 0.5 for n in result.items)


def test_explicit_pagerank_weight_and_invalid_parameters(network):
    result = (
        Q.nodes()
        .compute("pagerank", weight=None, alpha=0.7)
        .execute(network, progress=False)
    )
    assert result.attributes["pagerank"] == pytest.approx(
        nx.pagerank(network.core_network, weight=None, alpha=0.7)
    )
    with pytest.raises(DslExecutionError, match="Invalid parameters"):
        Q.nodes().compute("pagerank", typo=True).execute(network, progress=False)


def test_preselected_operator_path(network):
    from py3plex.dsl.executor import _execute_select_with_items

    query = Q.nodes().compute("node_attribute", name="custom").having(custom__gte=2)
    network.core_network.nodes[(1, "a")]["custom"] = 2
    result = _execute_select_with_items(
        network, query.to_ast().select, [(1, "a"), ("1", "a")]
    )
    assert result.items == [(1, "a")]


def test_edge_result_filters(network):
    network.core_network = nx.DiGraph(network.core_network)
    result = (
        Q.edges()
        .compute("edge_betweenness_centrality", alias="score")
        .having(score__gt=0)
        .filter_expr("weight >= 2")
        .execute(network, progress=False)
    )
    assert result.items


def test_centrality_ratio_recipe(network):
    result = (
        Q.nodes()
        .compute("layer_centrality", alias="layer_pr")
        .compute("collapsed_centrality", alias="collapsed_pr")
        .across_layers(median_pr="median(layer_pr)", collapsed_pr="mean(collapsed_pr)")
        .mutate(ratio=lambda row: row["median_pr"] / row["collapsed_pr"])
        .order_by("-ratio")
        .limit(3)
        .execute(network, progress=False)
    )
    ratios = [result.attributes["ratio"][node] for node in result.items]
    assert ratios == sorted(ratios, reverse=True)


def test_layer_and_mean_collapsed_pagerank(network):
    result = (
        Q.nodes()
        .compute("layer_centrality", alias="layer_pr")
        .compute("collapsed_centrality", alias="collapsed_pr")
        .execute(network, progress=False)
    )
    graph = network.core_network
    for layer in ("a", "b"):
        expected = nx.pagerank(graph.subgraph(n for n in graph if n[1] == layer))
        assert {n: result.attributes["layer_pr"][n] for n in expected} == pytest.approx(
            expected
        )
    collapsed = nx.DiGraph()
    collapsed.add_nodes_from((1, "1", "x", "isolated"))
    collapsed.add_weighted_edges_from([(1, "x", 8), ("x", "1", 1), ("1", "x", 3)])
    expected = nx.pagerank(collapsed)
    assert {
        n[0]: result.attributes["collapsed_pr"][n] for n in result.items
    } == pytest.approx(expected)


def test_cross_layer_medians_keep_mixed_ids(network):
    result = (
        Q.nodes()
        .compute("layer_centrality", alias="score")
        .across_layers(median_score="median(score)")
        .order_by("-median_score")
        .limit(3)
        .execute(network, progress=False)
    )
    assert len(result.items) == 3
    values = [result.attributes["median_score"][n] for n in result.items]
    assert values == sorted(values, reverse=True)
    full = (
        Q.nodes()
        .compute("layer_centrality", alias="score")
        .across_layers(median_score="median(score)")
        .execute(network, progress=False)
    )
    assert len(full.items) == 4 and 1 in full.items and "1" in full.items


@pytest.mark.parametrize("uq", [False, True])
def test_layer_communities_scope_stability_and_source_immutability(network, uq, caplog):
    original = copy.deepcopy(network.core_network)
    query = (
        Q.nodes()
        .from_layers(L["a"])
        .per_layer()
        .community(method="louvain", n_iterations=3, top_k=2, random_state=0)
    )
    if uq:
        query.uq(method="seed", n_samples=3, seed=0)
    ast = query.to_ast()
    with caplog.at_level(logging.INFO):
        result = query.execute(network, progress=True)
    again = query.execute(network, progress=False)
    assert all(n[1] == "a" for n in result.items)
    assert result.attributes == again.attributes
    assert set(result.meta["community_detection"]["layers"]) == {"a"}
    assert "Community layer a (1/1)" in caplog.text
    if uq:
        assert "Community replicate 3/3" in caplog.text
    assert query.to_ast() == ast
    assert nx.utils.graphs_equal(network.core_network, original)
    assert all(
        0 <= p <= 1 for p in result.attributes["top_community_probability"].values()
    )


def test_empty_and_singleton_community_uq():
    for nodes in ([], [{"source": "only", "type": "a"}]):
        net = multi_layer_network(directed=False)
        net.add_nodes(nodes)
        result = (
            Q.nodes()
            .per_layer()
            .community(method="louvain")
            .uq(method="seed", n_samples=3, seed=0)
            .execute(net, progress=False)
        )
        assert len(result.items) == len(nodes)
        if nodes:
            assert result.attributes["top_community_probability"][("only", "a")] == 1


def test_top_community_ties_and_having(network):
    from py3plex.dsl.analysis import top_community_nodes

    assert top_community_nodes({"first": 10, "second": 2, "third": 1}, 2) == {
        "first",
        "second",
    }
    result = (
        Q.nodes()
        .per_layer()
        .community(method="louvain", n_iterations=3)
        .uq(method="seed", n_samples=3, seed=0)
        .having(top_community_probability=1)
        .execute(network, progress=False)
    )
    assert result.items
    assert all(
        result.attributes["top_community_probability"][n] == 1 for n in result.items
    )


def test_community_size_summary():
    result = QueryResult(
        "nodes",
        [],
        meta={
            "community_detection": {
                "scope": "per_layer",
                "layers": {"a": {"community_sizes": [[2, 1], [3]]}},
            },
        },
    )
    frame = result.community_size_summary()
    assert frame.iloc[0]["mean_size"] == 2
    assert frame.iloc[0]["std_size"] == pytest.approx(np.std([2, 1, 3]))
    assert frame.iloc[0]["mean_count"] == 1.5
    assert frame.iloc[0]["std_count"] == 0.5
    assert frame.iloc[0]["n_runs"] == 2


def test_histogram_selected_values_and_log_bins():
    result = QueryResult(
        "nodes",
        ["a", "b", "c"],
        {"score": {"a": 0, "b": {"mean": 2}, "c": 20, "extra": 100}},
    )
    ax = result.histogram("score", bins=2, log_x=True)
    assert ax.get_xscale() == "log"
    assert sum(p.get_height() for p in ax.patches) == 2
    assert np.diff(
        np.log([ax.patches[0].get_x(), ax.patches[1].get_x(), 20])
    ) == pytest.approx([np.log(10) / 2] * 2)
    with pytest.raises(DslExecutionError):
        result.histogram("missing")


def test_report_pdf_query_evidence_and_io(network, tmp_path):
    from py3plex.exceptions import Py3plexIOError

    result = Q.nodes().compute("degree").limit(2).execute(network, progress=False)
    assert result.meta["query_ast"]["select"]["compute"][0]["name"] == "degree"
    path = result.report_pdf(tmp_path / "report.pdf", title="Layer analysis")
    assert path.read_bytes().startswith(b"%PDF")
    assert path.stat().st_size > 1000
    with pytest.raises(Py3plexIOError):
        result.report_pdf(tmp_path / "missing" / "report.pdf")
