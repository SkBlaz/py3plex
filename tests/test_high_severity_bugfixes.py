"""Focused regression tests for the 8 high-severity logical bug fixes."""

import networkx as nx
import pytest

from py3plex import config
from py3plex.algorithms.community_detection.label_propagation import (
    multilayer_label_propagation_supra,
    multiplex_label_propagation_consensus,
)
from py3plex.algorithms.community_detection.multilayer_modularity import (
    build_supra_modularity_matrix,
    multilayer_modularity,
)
from py3plex.core import multinet
from py3plex.dsl import F, Q
from py3plex.dsl.serializer import ast_to_dsl
from py3plex.nullmodels.models import edge_swap_model
from py3plex.pipeline import LoadStep
from py3plex.workflows import WorkflowConfig, WorkflowRunner


# ---------------------------------------------------------------------------
# Fix #1: flatten_to_monoplex undirected edge canonicalization
# ---------------------------------------------------------------------------


def test_flatten_to_monoplex_merges_reversed_undirected_edges():
    net = multinet.multi_layer_network(directed=False, verbose=False)
    net.add_edges(
        [
            {"source": "A", "target": "B", "source_type": "L1", "target_type": "L1", "weight": 2.0},
            {"source": "B", "target": "A", "source_type": "L2", "target_type": "L2", "weight": 5.0},
        ]
    )

    flat_union = net.flatten_to_monoplex(method="union")
    assert flat_union.number_of_edges() == 1
    assert flat_union["A"]["B"]["weight"] == pytest.approx(7.0)

    flat_count = net.flatten_to_monoplex(method="count")
    assert flat_count["A"]["B"]["weight"] == 2

    flat_first = net.flatten_to_monoplex(method="first")
    assert flat_first["A"]["B"]["weight"] == pytest.approx(2.0)


def test_flatten_to_monoplex_preserves_directed_edge_orientation():
    net = multinet.multi_layer_network(directed=True, verbose=False)
    net.add_edges(
        [
            {"source": "A", "target": "B", "source_type": "L1", "target_type": "L1", "weight": 2.0},
            {"source": "B", "target": "A", "source_type": "L2", "target_type": "L2", "weight": 5.0},
        ]
    )

    flat = net.flatten_to_monoplex(method="union")
    assert flat.is_directed()
    assert flat.number_of_edges() == 2
    assert flat["A"]["B"]["weight"] == pytest.approx(2.0)
    assert flat["B"]["A"]["weight"] == pytest.approx(5.0)


# ---------------------------------------------------------------------------
# Fix #2: aggregate_edges supports count, sum, mean, max and undirected keys
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "metric,expected",
    [
        ("count", 2.0),
        ("sum", 6.0),
        ("mean", 3.0),
        ("max", 4.0),
    ],
)
def test_aggregate_edges_metrics_and_undirected_canonicalization(metric, expected):
    net = multinet.multi_layer_network(directed=False, verbose=False)
    net.add_edges(
        [
            {"source": "A", "target": "B", "source_type": "L1", "target_type": "L1", "weight": 2.0},
            {"source": "B", "target": "A", "source_type": "L2", "target_type": "L2", "weight": 4.0},
        ]
    )

    agg = net.aggregate_edges(metric=metric, normalize_by="raw")
    assert agg.has_edge("A", "B")
    assert agg["A"]["B"]["weight"] == pytest.approx(expected)


# ---------------------------------------------------------------------------
# Fix #3: Directed multilayer_modularity & build_supra_modularity_matrix
# ---------------------------------------------------------------------------


def test_directed_multilayer_modularity_uses_out_and_in_degrees():
    # Directed star: A -> B, A -> C (out-degrees: A=2, B=0, C=0; in-degrees: A=0, B=1, C=1)
    net = multinet.multi_layer_network(directed=True, verbose=False)
    net.add_edges(
        [
            {"source": "A", "target": "B", "source_type": "L1", "target_type": "L1", "weight": 1.0},
            {"source": "A", "target": "C", "source_type": "L1", "target_type": "L1", "weight": 1.0},
        ]
    )
    # Put all nodes in a single community:
    # Under Leicht-Newman directed null model:
    # sum_{i,j} A_ij = 2, sum_{i,j} k_i^out * k_j^in / m = (2 * 2) / 2 = 2 -> Q = 0.0
    # Under the buggy k_i^out * k_j^out / m: (2 * 2) / 2 = 2 for all in one comm,
    # so test community {A, B} vs {C}:
    # A->B has A_AB=1, k_A^out=2, k_B^in=1 -> expected = 2*1/2 = 1.0 -> contribution 0.0
    # (Whereas buggy k_A^out*k_B^out/m = 2*0/2 = 0 -> contribution 1.0, giving Q = 0.5!)
    communities = {("A", "L1"): 0, ("B", "L1"): 0, ("C", "L1"): 1}

    Q_val = multilayer_modularity(net, communities, gamma=1.0, omega=0.0)
    assert Q_val == pytest.approx(0.0)

    B, nodes = build_supra_modularity_matrix(net, gamma=1.0, omega=0.0)
    idx_a = nodes.index(("A", "L1"))
    idx_b = nodes.index(("B", "L1"))
    # B[A, B] = A[A, B] - k_A^out * k_B^in / m = 1 - (2 * 1) / 2 = 0.0
    assert B[idx_a, idx_b] == pytest.approx(0.0)


# ---------------------------------------------------------------------------
# Fix #4: label_propagation tuple unpacking and directedness
# ---------------------------------------------------------------------------


def test_label_propagation_uses_intralayer_edges():
    net = multinet.multi_layer_network(directed=False, verbose=False)
    # Two complete K4 cliques in layer L1 with no edges between them
    edges = []
    for clique in (["a1", "a2", "a3", "a4"], ["b1", "b2", "b3", "b4"]):
        for i in range(len(clique)):
            for j in range(i + 1, len(clique)):
                edges.append(
                    {
                        "source": clique[i],
                        "target": clique[j],
                        "source_type": "L1",
                        "target_type": "L1",
                    }
                )
    net.add_edges(edges)

    res_supra = multilayer_label_propagation_supra(net, omega=0.5, max_iter=50, random_state=42)
    labels_supra = res_supra["partition_supra"]
    # Every node within each clique must converge to the same label, and the two cliques differ
    clique_a_labels = {labels_supra[(n, "L1")] for n in ["a1", "a2", "a3", "a4"]}
    clique_b_labels = {labels_supra[(n, "L1")] for n in ["b1", "b2", "b3", "b4"]}
    assert len(clique_a_labels) == 1
    assert len(clique_b_labels) == 1
    assert clique_a_labels != clique_b_labels

    res_cons = multiplex_label_propagation_consensus(net, max_iter=50, random_state=42)
    labels_cons = res_cons["partition_nodes"]
    assert len({labels_cons[n] for n in ["a1", "a2", "a3", "a4"]}) == 1
    assert len({labels_cons[n] for n in ["b1", "b2", "b3", "b4"]}) == 1


def test_label_propagation_respects_directed_edges():
    # Directed chain: A -> B -> C (A has no incoming edges, so A's label never changes
    # and must propagate forward to B and C).
    net = multinet.multi_layer_network(directed=True, verbose=False)
    net.add_edges(
        [
            {"source": "A", "target": "B", "source_type": "L1", "target_type": "L1"},
            {"source": "B", "target": "C", "source_type": "L1", "target_type": "L1"},
        ]
    )

    res = multilayer_label_propagation_supra(net, omega=0.0, max_iter=20, random_state=0)
    labels = res["partition_supra"]
    # A has 0 incoming edges, so its initial label (0 if first, or its own unique id) stays fixed
    # and both B and C adopt A's label.
    assert labels[("A", "L1")] == labels[("B", "L1")] == labels[("C", "L1")]


# ---------------------------------------------------------------------------
# Fix #5: _swap_directed_edges preserves layer pairs when preserve_coupling=True
# ---------------------------------------------------------------------------


def test_directed_edge_swap_preserves_multiplex_layer_pairs():
    net = multinet.multi_layer_network(
        network_type="multiplex", directed=True, verbose=False
    )
    edges = []
    # Two layers, each with a 6-node directed cycle (all intralayer)
    nodes = [f"n{i}" for i in range(6)]
    for layer in ("L1", "L2"):
        for i in range(6):
            edges.append(
                {
                    "source": nodes[i],
                    "target": nodes[(i + 1) % 6],
                    "source_type": layer,
                    "target_type": layer,
                }
            )
    net.add_edges(edges)

    swapped = edge_swap_model(net, num_swaps=50, seed=42)

    for u, v, data in swapped.core_network.edges(data=True):
        if data.get("type") != "coupling":
            assert u[1] == v[1], f"Intralayer directed swap leaked across layers: {u} -> {v}"

    # Verify in/out degrees are still preserved
    for node in net.core_network.nodes():
        assert swapped.core_network.in_degree(node) == net.core_network.in_degree(node)
        assert swapped.core_network.out_degree(node) == net.core_network.out_degree(node)


# ---------------------------------------------------------------------------
# Fix #6: BooleanExpression AND/OR grouping & precedence
# ---------------------------------------------------------------------------


def test_boolean_expression_and_or_precedence():
    net = multinet.multi_layer_network(directed=False, verbose=False)
    net.add_edges(
        [
            {"source": "A", "target": "B", "source_type": "L1", "target_type": "L1"},
            {"source": "A", "target": "C", "source_type": "L1", "target_type": "L1"},
            {"source": "D", "target": "E", "source_type": "L2", "target_type": "L2"},
            {"source": "F", "target": "G", "source_type": "L3", "target_type": "L3"},
        ]
    )
    # Degrees: (A,L1)=2, (B,L1)=1, (C,L1)=1, (D,L2)=1, (E,L2)=1, (F,L3)=1, (G,L3)=1

    # (degree > 1) AND (layer == L1 OR layer == L2) -> ONLY (A, L1)
    # Without parenthesized grouping, this was flattened to (degree > 1 AND layer == L1) OR (layer == L2),
    # erroneously returning (D, L2) and (E, L2) as well!
    q1 = Q.nodes().where((F.degree > 1) & ((F.layer == "L1") | (F.layer == "L2")))
    res1 = q1.execute(net)
    assert set(res1.items) == {("A", "L1")}

    # Chained .where() after an OR expression must also preserve grouping
    q2 = Q.nodes().where((F.layer == "L1") | (F.layer == "L2")).where(degree__gt=1)
    res2 = q2.execute(net)
    assert set(res2.items) == {("A", "L1")}

    # Serializer should emit parentheses around the grouped OR expression
    dsl_str = ast_to_dsl(q1.to_ast())
    assert "(" in dsl_str and ")" in dsl_str


# ---------------------------------------------------------------------------
# Fix #7: fastpath float/non-integer/non-finite degree bounds
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "kwargs",
    [
        {"degree__gt": 1.5},
        {"degree__gte": 1.5},
        {"degree__lt": 1.5},
        {"degree__lte": 1.5},
        {"degree__eq": 1.5},
        {"degree__gt": 2.0},
        {"degree__lt": 2.0},
        {"degree__gt": float("nan")},
        {"degree__lt": float("inf")},
    ],
)
def test_fastpath_float_degree_bounds_match_baseline(kwargs):
    net = multinet.multi_layer_network(directed=False, verbose=False)
    net.add_edges(
        [
            {"source": "A", "target": "B", "source_type": "L1", "target_type": "L1"},
            {"source": "A", "target": "C", "source_type": "L1", "target_type": "L1"},
            {"source": "A", "target": "D", "source_type": "L1", "target_type": "L1"},
            {"source": "B", "target": "C", "source_type": "L1", "target_type": "L1"},
        ]
    )
    # Degrees: A=3, B=2, C=2, D=1

    orig = config.DSL_FAST_PATH_ENABLED
    try:
        config.DSL_FAST_PATH_ENABLED = True
        fast_res = Q.nodes().where(**kwargs).execute(net, optimize=False)

        config.DSL_FAST_PATH_ENABLED = False
        base_res = Q.nodes().where(**kwargs).execute(net, optimize=False)
    finally:
        config.DSL_FAST_PATH_ENABLED = orig

    assert set(fast_res.items) == set(base_res.items)


# ---------------------------------------------------------------------------
# Fix #8: pipeline.py & workflows.py GraphML loading produces valid multinet
# ---------------------------------------------------------------------------


def test_pipeline_and_workflow_graphml_loading(tmp_path):
    g = nx.Graph()
    g.add_edge("Alice", "Bob", weight=1.5)
    g.add_edge("Bob", "Carol", weight=2.0)
    graphml_path = tmp_path / "sample.graphml"
    nx.write_graphml(g, graphml_path)

    # Pipeline LoadStep
    step = LoadStep(path=str(graphml_path), input_type="graphml", directed=False)
    net = step.transform(None)
    nodes = list(net.get_nodes())
    assert len(nodes) == 3
    assert all(isinstance(n, tuple) and len(n) == 2 for n in nodes)
    assert len(list(net.get_edges())) == 2
    res = Q.nodes().compute("degree").execute(net)
    assert len(res.items) == 3

    # WorkflowRunner
    wf_config = WorkflowConfig(
        {
            "name": "graphml-test",
            "datasets": [
                {
                    "name": "g1",
                    "type": "file",
                    "path": str(graphml_path),
                    "input_type": "graphml",
                    "directed": False,
                }
            ],
            "operations": [
                {"type": "stats", "dataset": "g1", "parameters": {}},
            ],
        }
    )
    runner = WorkflowRunner(wf_config, strict=True)
    runner.run()
    assert runner.successful is True
    loaded = runner.datasets["g1"]
    assert all(isinstance(n, tuple) and len(n) == 2 for n in loaded.get_nodes())
