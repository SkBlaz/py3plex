"""Scientific-answer checks for the book's CPython 3.12 companion."""

import hashlib
import json
import sys

import networkx as nx
import numpy as np
import pytest

from scripts import book_companion as book
from py3plex.dsl import L, Q

pytestmark = pytest.mark.skipif(
    sys.version_info[:2] != (3, 12) or nx.__version__ != "3.5",
    reason="The book companion is supported in its locked CPython 3.12 environment",
)


def test_commuter_identity_routes_and_hand_checked_degrees():
    net = book.commuter_network()
    graph = net.core_network
    assert len(graph) == 15
    assert {n[0] for n in graph} == set("ABCDE")
    assert len([1 for _, _, d in graph.edges(data=True) if d["type"] == "route"]) == 11
    assert (
        len([1 for _, _, d in graph.edges(data=True) if d["type"] == "coupling"]) == 15
    )
    assert dict(book.layer_graph(net, "metro").degree()) == {
        ("A", "metro"): 1,
        ("B", "metro"): 2,
        ("C", "metro"): 2,
        ("D", "metro"): 2,
        ("E", "metro"): 1,
    }
    assert graph.degree(("A", "metro")) == 3
    assert {
        frozenset(node[0] for node in component)
        for component in nx.connected_components(book.layer_graph(net, "bus"))
    } == {frozenset("ACE"), frozenset("BD")}
    assert all(
        d["cost_min"] == 3
        for _, _, d in graph.edges(data=True)
        if d["type"] == "coupling"
    )


def test_bridge_hand_calculation_and_independent_path_enumeration():
    graph = book.bridge_graph()
    values = nx.betweenness_centrality(graph, normalized=False)
    assert values == {"a": 0, "b": 0, "c": 8, "x": 9, "d": 8, "e": 0, "f": 0}
    independent = dict.fromkeys(graph, 0.0)
    for a in graph:
        for b in graph:
            if str(a) >= str(b):
                continue
            paths = list(nx.all_shortest_paths(graph, a, b))
            for path in paths:
                for node in path[1:-1]:
                    independent[node] += 1 / len(paths)
    assert independent == values
    assert graph.degree("x") == 2 < graph.degree("c")


def test_scope_contract_and_deliberate_error_is_caught():
    scopes = book.scope_demo(book.commuter_network())
    centrality = scopes["restricted"].attributes["betweenness_centrality"]
    assert centrality[("C", "metro")] == pytest.approx(2 / 3)
    assert centrality[("B", "metro")] == 0.5
    # The deliberately wrong assertion must fail, not merely warn.
    with pytest.raises(AssertionError):
        assert scopes["grouped"].attributes["betweenness_centrality"][
            ("C", "metro")
        ] == pytest.approx(2 / 3)


def test_degree_scope_exception_and_explicit_single_layer():
    net = book.commuter_network()
    aggregate = (
        Q.nodes().from_layers(L["metro"]).compute("degree").execute(net, progress=False)
    )
    intra = (
        Q.nodes()
        .from_layers(L["metro"])
        .compute("degree", kind="intra")
        .execute(net, progress=False)
    )
    assert aggregate.attributes["degree"][("C", "metro")] == 4
    assert intra.attributes["degree"][("C", "metro")] == 2


def test_repeated_prominence_without_cross_layer_paths():
    net = book.disconnected_paths()
    selection = book.repeated_selection(net, top_k=1)
    assert selection["ranking"] == ["x"]
    assert selection["counts"]["x"] == 2
    assert set(book.cross_layer_brokerage(nx.Graph(net.core_network)).values()) == {0}


def test_cross_layer_brokerage_known_single_transfer():
    graph = nx.Graph()
    graph.add_edge(("a", "one"), ("x", "one"), cost_min=1)
    graph.add_edge(("x", "one"), ("x", "two"), cost_min=3)
    graph.add_edge(("x", "two"), ("b", "two"), cost_min=1)
    scores = book.cross_layer_brokerage(graph)
    # Three admissible pairs; two go through each x replica internally.
    assert scores[("x", "one")] == pytest.approx(2 / 3)
    assert scores[("x", "two")] == pytest.approx(2 / 3)
    assert scores[("a", "one")] == scores[("b", "two")] == 0


def test_coverage_missing_replica_tie_and_entity_order():
    registry_before = dict(book.measure_registry._measures)
    rows, outputs = book.coverage_example()
    assert book.measure_registry._measures == registry_before
    assert set(outputs["all"]) == {("A", layer) for layer in ("one", "two", "three")}
    assert {p for p, _ in outputs["at_least"]} == {"A", "C"}
    assert outputs["at_least"] == outputs["fraction"]
    assert ("C", "one") in outputs["any"] and ("B", "one") not in outputs["any"]
    assert ("B", "three") not in outputs["any"]
    scores = book.entity_scores(
        {(r["person"], r["layer"]): r["score"] for r in rows},
        ("A", "B", "C"),
        ("one", "two", "three"),
    )
    assert scores == {"A": 9, "B": 4, "C": 5}
    assert book.ranked(scores) == ["A", "C", "B"]
    assert book.ranked({"B": 2, "A": 2}) == ["A", "B"]


def test_coverage_absent_group_empty_formed_group_and_empty_network():
    net = book.disconnected_paths()
    filtered = (
        Q.nodes()
        .where(layer="one")
        .per_layer()
        .top_k(1, "degree")
        .end_grouping()
        .coverage(mode="all")
        .execute(net, progress=False)
    )
    assert len(filtered.items) == 1
    empty_groups = (
        Q.nodes()
        .per_layer()
        .top_k(0, "degree")
        .end_grouping()
        .coverage(mode="fraction", p=1)
        .execute(net, progress=False)
    )
    assert empty_groups.items == []
    empty = book.multi_layer_network(directed=False, verbose=False)
    assert (
        Q.nodes()
        .per_layer()
        .end_grouping()
        .coverage(mode="all")
        .execute(empty, progress=False)
        .items
    ) == []


def test_bootstrap_preserves_identity_and_reruns_same_selection():
    net = book.social_network()
    original = net.core_network.copy()
    replicate = book.bootstrap_network(net, np.random.default_rng(book.SEED))
    assert set(replicate.core_network) == set(original)

    def coupling(g):
        return [
            (a, b, k, d) for a, b, k, d in g.edges(keys=True, data=True) if a[1] != b[1]
        ]

    assert coupling(replicate.core_network) == coupling(original)
    assert nx.utils.graphs_equal(net.core_network, original)
    result = book.social_uncertainty(net, samples=12)
    assert result == book.social_uncertainty(net, samples=12)
    rng = np.random.default_rng(book.SEED)
    counts = dict.fromkeys(book.STATIONS, 0)
    differences = []
    for _ in range(12):
        selection = book.repeated_selection(book.bootstrap_network(net, rng))
        differences.append(selection["scores"]["D"] - selection["scores"]["C"])
        for p in selection["ranking"][:3]:
            counts[p] += 1
    assert result["membership"] == {p: counts[p] / 12 for p in counts}
    assert result["paired_D_minus_C"] == differences


def test_null_preserves_layer_degrees_confidence_and_observability():
    net = book.biology_network()
    null = book.degree_null_network(net, np.random.default_rng(book.SEED))
    assert set(net.core_network) == set(null.core_network)
    for layer in {n[1] for n in net.core_network}:
        original = net.core_network.subgraph(
            n for n in net.core_network if n[1] == layer
        )
        randomized = null.core_network.subgraph(
            n for n in null.core_network if n[1] == layer
        )
        assert dict(original.degree()) == dict(randomized.degree())
        assert sorted(
            d["confidence"] for _, _, d in original.edges(data=True)
        ) == sorted(d["confidence"] for _, _, d in randomized.edges(data=True))


def test_disruption_changes_cost_not_input_and_service_is_monotone():
    net = book.commuter_network()
    original = net.core_network.copy()
    disrupted = book.disrupted_network(net)
    assert nx.utils.graphs_equal(net.core_network, original)
    for a, b, k, data in disrupted.core_network.edges(keys=True, data=True):
        before = original[a][b][k]
        if a[1] == b[1] == "metro":
            assert data["capacity_per_hour"] == 600
            assert data["cost_min"] == pytest.approx(before["time_min"] / 0.6)
        else:
            assert data == before
    before = dict(nx.all_pairs_dijkstra_path_length(original, weight="cost_min"))
    after = dict(
        nx.all_pairs_dijkstra_path_length(disrupted.core_network, weight="cost_min")
    )
    assert all(
        after[a][b] >= cost
        for a, values in before.items()
        for b, cost in values.items()
    )
    assert book.accessibility(net)["mean_cost_min"] == 8
    assert book.accessibility(disrupted)["mean_cost_min"] > 8


def test_relabeling_invariant_and_simpler_representation_negative_control():
    net = book.commuter_network()
    mapping = {n: ("renamed-" + n[0], n[1]) for n in net.core_network}
    graph = nx.Graph(net.core_network)
    scores = book.cross_layer_brokerage(graph)
    renamed = book.cross_layer_brokerage(nx.relabel_nodes(graph, mapping))
    assert all(
        renamed[mapping[n]] == pytest.approx(score) for n, score in scores.items()
    )
    redundant = book.redundant_network()
    flat = redundant.flatten_to_monoplex(method="first")
    aggregate = book.entity_scores(
        dict(redundant.core_network.degree()), book.STATIONS, book.LAYERS
    )
    assert book.ranked(dict(flat.degree())) == book.ranked(aggregate)


def test_layout_claim_is_independent_of_layout_seed(tmp_path):
    net = book.commuter_network()
    before = net.core_network.copy()
    flat = net.flatten_to_monoplex(method="first")
    assert set(flat.neighbors("C")) == set("ABDE")
    flat.remove_node("C")
    assert nx.is_connected(flat)
    book.figures(net, tmp_path)
    assert (tmp_path / "representations.png").stat().st_size > 1000
    assert (tmp_path / "layouts.png").stat().st_size > 1000
    assert nx.utils.graphs_equal(net.core_network, before)


def test_generated_evidence_is_hashed_and_plan_is_complete(tmp_path):
    pytest.importorskip("sphinx")
    manifest = book.generate(tmp_path)
    for path, digest in manifest["sha256"].items():
        source = book.ROOT / path if "/" in path else tmp_path / path
        assert hashlib.sha256(source.read_bytes()).hexdigest() == digest
    assert len(manifest["source_commit"]) == 40
    plan = json.loads((tmp_path / "plan.json").read_text())
    assert "R006" in plan["rule_ids_applied"]
    assert "PASS" in (tmp_path / "plan.txt").read_text()
    assert max(map(len, (tmp_path / "plan.txt").read_text().splitlines())) <= 72
    assert json.loads((tmp_path / "manifest.json").read_text()) == manifest
