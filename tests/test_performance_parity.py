"""Exact regression oracles for the performance paths (not timing tests)."""

import networkx as nx
import numpy as np
import pytest

from py3plex.core.multinet import multi_layer_network
from py3plex.dsl import Q
from py3plex.dsl.result import QueryResult
from py3plex.uncertainty.resampling_graph import (
    _add_sample_edge,
    _bootstrap_edges,
    _edge_sample_base,
)


def graph_records(graph):
    """Include adjacency iteration, which a node/edge set comparison misses."""
    return (
        type(graph),
        graph.graph,
        list(graph.nodes(data=True)),
        [(node, list(neighbors)) for node, neighbors in graph.adj.items()],
        list(graph.edges(keys=True, data=True)) if graph.is_multigraph()
        else list(graph.edges(data=True)),
        [(node, list(graph.pred[node])) for node in graph]
        if graph.is_directed() else None,
    )


@pytest.mark.parametrize("kind", [nx.Graph, nx.DiGraph, nx.MultiGraph, nx.MultiDiGraph])
def test_complete_export_matches_networkx_copy_order_and_independence(kind):
    graph = kind(label={"nested": True})
    graph.add_nodes_from(["z", 0, "", "isolated", "a"])
    graph.add_edges_from([("a", 0), ("z", "a"), ("", "z"), ("z", "z")])
    graph.add_edge("a", 0, weight=0.1)
    net = multi_layer_network(directed=graph.is_directed(), verbose=False)
    net.core_network = graph
    items = list(graph)
    result = QueryResult(
        "nodes", items, {"metric": [1.5, -0.0], "other": {0: {"mean": 0.1}}}
    )
    reference = graph.copy()
    reference.nodes["z"]["metric"] = 1.5
    reference.nodes[0]["metric"] = -0.0
    reference.nodes[0]["other"] = {"mean": 0.1}
    exported = result.to_networkx(net)
    assert graph_records(exported) == graph_records(reference)
    assert exported.nodes[0]["metric"].hex() == (-0.0).hex()
    exported.nodes["z"]["added"] = True
    exported.graph["added"] = True
    edge = next(iter(exported.edges))
    exported.edges[edge]["added"] = True
    assert "added" not in graph.nodes["z"]
    assert "added" not in graph.graph
    assert all("added" not in data for *_, data in graph.edges(data=True))
    assert result.attributes["metric"] == [1.5, -0.0]
    assert list(result.items) == items
    assert list(result.to_networkx(net)) == items
    assert list(QueryResult("nodes", [], {}).to_networkx(net)) == []
    assert list(QueryResult("nodes", ["isolated"], {}).to_networkx(net)) == ["isolated"]


def test_export_retains_custom_copy_hook():
    class CustomGraph(nx.Graph):
        def copy(self, as_view=False):
            result = super().copy(as_view=as_view)
            result.graph["custom_copy"] = True
            return result

    net = multi_layer_network(verbose=False)
    net.core_network = CustomGraph()
    net.core_network.add_node("a")
    assert QueryResult("nodes", ["a"], {}).to_networkx(net).graph["custom_copy"]


def test_export_matches_instance_attribute_factory_copy_semantics():
    from collections import OrderedDict

    graph = nx.MultiGraph()
    graph.node_attr_dict_factory = OrderedDict
    graph.edge_attr_dict_factory = OrderedDict
    graph.add_edge("a", "b", weight=0.1)
    net = multi_layer_network(verbose=False)
    net.core_network = graph
    actual = QueryResult("nodes", list(graph), {}).to_networkx(net)
    reference = graph.copy()
    assert graph_records(actual) == graph_records(reference)
    assert type(actual.nodes["a"]) is type(reference.nodes["a"])
    assert type(actual.edges["a", "b", 0]) is type(reference.edges["a", "b", 0])


@pytest.mark.parametrize("directed", [False, True])
@pytest.mark.parametrize("multiplex", [False, True])
def test_batched_bootstrap_matches_scalar_keys_attributes_and_rng(directed, multiplex):
    net = multi_layer_network(directed=directed, verbose=False)
    net.add_nodes([{"source": "isolate", "type": "L", "label": "kept"}])
    net.add_edges([
        {"source": "a", "target": "b", "source_type": "L", "target_type": "L",
         "key": key, "weight": value, "nested": {"data": [key]}}
        for key, value in [(7, 0.1), (0, 0.3), ("x", -0.0)]
    ])
    net.add_edges([["a", "L", "a", "L", 2.5], ["a", "L", "a", "M", 0.7]],
                  input_type="list")
    if multiplex:
        net.network_type = "multiplex"
        for u, v, key, data in net.core_network.edges(keys=True, data=True):
            if u[1] != v[1]:
                data["type"] = "coupling"
    before = graph_records(net.core_network)
    for seed in range(12):
        old_rng, new_rng = np.random.default_rng(seed), np.random.default_rng(seed)
        reference, edges = _edge_sample_base(net, bootstrap=True)
        counts = {}
        for index in old_rng.integers(len(edges), size=len(edges)):
            counts[index] = counts.get(index, 0) + 1
        for index in counts:
            _add_sample_edge(reference.core_network, *edges[index])
        for index, count in counts.items():
            u, v, _, attrs = edges[index]
            for _ in range(count - 1):
                _add_sample_edge(reference.core_network, u, v, None, attrs)
        actual = _bootstrap_edges(net, new_rng)
        assert graph_records(actual.core_network) == graph_records(reference.core_network)
        assert old_rng.bit_generator.state == new_rng.bit_generator.state
    assert graph_records(net.core_network) == before


def _reference_modularity(net, communities, gamma, omega):
    """Frozen HEAD sparse reduction order; no algebraic/tolerance oracle."""
    import scipy.sparse as sp

    adjacency = sp.csr_matrix(net.get_supra_adjacency_matrix())
    replicas = list(net.node_order_in_matrix) if net.network_type == "multiplex" else list(net.get_nodes())
    layers = list(net.layers)
    indices = {layer: [] for layer in layers}
    membership = {layer: {} for layer in layers}
    for index, (node, layer) in enumerate(replicas):
        indices[layer].append(index)
        membership[layer][node] = communities.get((node, layer), -1)
    score = total = 0.0
    for i, layer in enumerate(layers):
        rows = indices[layer]
        block = adjacency[rows, :][:, rows].tocoo()
        mass = float(block.data.sum())
        total += mass
        groups = np.asarray(list(membership[layer].values()))
        assigned = groups != -1
        within = assigned[block.row] & (groups[block.row] == groups[block.col])
        score += block.data[within].sum()
        if mass > 0 and assigned.any():
            out_degree = np.bincount(block.row, weights=block.data, minlength=len(rows))
            _, labels = np.unique(groups[assigned], return_inverse=True)
            out_volumes = np.bincount(labels, weights=out_degree[assigned])
            if getattr(net, "directed", False):
                in_degree = np.bincount(block.col, weights=block.data, minlength=len(rows))
                in_volumes = np.bincount(labels, weights=in_degree[assigned])
            else:
                in_volumes = out_volumes
            resolution = gamma.get(layer, 1.0) if isinstance(gamma, dict) else gamma
            score -= resolution * np.dot(out_volumes, in_volumes) / mass
        for j, other in enumerate(layers):
            if i == j:
                continue
            coupling = omega[i, j] if isinstance(omega, np.ndarray) else omega
            common = membership[layer].keys() & membership[other].keys()
            total += coupling * len(common)
            if coupling > 0:
                score += coupling * sum(
                    membership[layer][node] != -1
                    and membership[layer][node] == membership[other][node]
                    for node in common
                )
    return float(score / total) if total else 0.0


@pytest.mark.parametrize("directed", [False, True])
@pytest.mark.parametrize("interleaved", [False, True])
@pytest.mark.parametrize("zero", [False, True])
def test_sparse_slice_preserves_float_and_csr_bits(directed, interleaved, zero):
    from py3plex.algorithms.community_detection.multilayer_modularity import multilayer_modularity

    net = multi_layer_network(directed=directed, verbose=False)
    replicas = [(i, layer) for layer in ["L", "M"] for i in range(5)]
    if interleaved:
        replicas.sort()
    replicas.remove((4, "M"))
    net.add_nodes([{"source": node, "type": layer} for node, layer in replicas])
    edges = [[i, layer, j, layer, 0.0 if zero else weight]
             for layer in ["L", "M"]
             for i, j, weight in [(0, 0, 0.1), (0, 1, 0.2), (0, 1, 0.3), (3, 0, 1e-9)]]
    net.add_edges(edges + [[0, "L", 0, "M", 0.0]], input_type="list")
    communities = {replica: i % 3 for i, replica in enumerate(replicas[:-2])}
    matrix = net.get_supra_adjacency_matrix().copy()
    for gamma, omega in [
        (1.0, 0.0), ({"L": 1.3}, np.array([[0, 0.1], [0.7, 0]])), (0.7, -0.2)
    ]:
        expected = _reference_modularity(net, communities, gamma, omega)
        assert multilayer_modularity(net, communities, gamma, omega).hex() == expected.hex()
    current = net.get_supra_adjacency_matrix()
    for attr in ["data", "indices", "indptr"]:
        assert getattr(current, attr).tobytes() == getattr(matrix, attr).tobytes()


def test_cheap_degree_variants_skip_hash_but_explicit_cache_invalidates(monkeypatch):
    from py3plex.dsl.program.cache import ProgramCache

    cache = ProgramCache()
    monkeypatch.setattr("py3plex.dsl.program.cache._global_cache", cache)
    net = multi_layer_network(directed=False, verbose=False)
    net.add_edges([["a", "L", "b", "L", 0.1]], input_type="list")
    program = Q.nodes().compute("degree", alias="deg").where(layer="L").order_by("deg").limit(2).compile()
    automatic = program.execute(net, seed=0, progress=False)
    disabled = program.execute(net, seed=0, progress=False, cache_policy="disabled")
    assert automatic.items == disabled.items
    assert automatic.attributes == disabled.attributes
    assert cache.size() == 0
    program.execute(net, seed=0, progress=False, cache_policy="enabled")
    program.execute(net, seed=0, progress=False, cache_policy="enabled")
    assert cache.statistics()["hits"] == 1
    net.core_network.add_edge(("a", "L"), ("b", "L"), weight=0.3)
    changed = program.execute(net, seed=0, progress=False, cache_policy="enabled")
    assert changed.attributes["deg"][("a", "L")] == 2
    net.core_network.nodes[("a", "L")]["label"] = "new"
    program.execute(net, seed=0, progress=False, cache_policy="enabled")
    assert cache.size() == 3


@pytest.mark.parametrize("optimize", [False, True])
@pytest.mark.parametrize("explain", [False, True])
def test_execution_shares_count_snapshot_and_retains_provenance(monkeypatch, optimize, explain):
    net = multi_layer_network(directed=False, verbose=False)
    net.add_edges([["a", "L", "b", "L", 1]], input_type="list")
    original = net.core_network.number_of_edges
    calls = []

    def count(*args, **kwargs):
        calls.append((args, kwargs))
        return original(*args, **kwargs)

    monkeypatch.setattr(net.core_network, "number_of_edges", count)
    result = Q.nodes().compute("degree").execute(
        net, optimize=optimize, explain_plan=explain, progress=False
    )
    assert result.attributes["degree"] == {("a", "L"): 1, ("b", "L"): 1}
    assert result.meta["provenance"]["network_fingerprint"] == {
        "node_count": 2, "edge_count": 1, "layer_count": 1, "layers": ["L"]
    }
    assert len(calls) == 1


def test_bootstrap_schema_checks_shared_batch_once(monkeypatch):
    import py3plex.dsl.executor as executor

    net = multi_layer_network(directed=False, verbose=False)
    net.add_edges([["a", "L", "b", "L", 1], ["b", "L", "c", "L", 1]], input_type="list")
    validate = executor.validate_uq_result_schema
    calls = []

    def checked(*args, **kwargs):
        calls.append(args)
        return validate(*args, **kwargs)

    monkeypatch.setattr(executor, "validate_uq_result_schema", checked)
    result = Q.nodes().compute("degree").uq(method="bootstrap", n_samples=8, seed=0).execute(net, progress=False)
    assert len(calls) == 1
    assert len(result.attributes["degree"]) == 3
    for row in result.attributes["degree"].values():
        validate(row, "degree")


@pytest.mark.parametrize("directed", [False, True])
def test_bulk_records_preserve_keys_order_input_and_version(directed):
    net = multi_layer_network(directed=directed, verbose=False)
    rows = [
        {"source": "a", "target": "b", "source_type": "L", "target_type": "L", "key": 7, "weight": 0.1},
        {"source": "a", "target": "b", "source_type": "L", "target_type": "L", "key": 7, "note": "updated"},
        {"source": "b", "target": "a", "weight": -0.0},
        {"source": "a", "target": "b", "source_type": "L", "target_type": "L", "weight": 0.3},
    ]
    originals = [row.copy() for row in rows]
    reference = multi_layer_network(directed=directed, verbose=False)
    for row in rows:
        reference.add_edges(row)
    net.add_edges(rows)
    assert graph_records(net.core_network) == graph_records(reference.core_network)
    assert net.network_version == 1
    assert rows == originals


@pytest.mark.parametrize("directed", [False, True])
@pytest.mark.parametrize("multigraph", [False, True])
def test_csv_batches_match_scalar_parser_at_chunk_boundary(monkeypatch, directed, multigraph):
    import csv
    import io
    from py3plex.core import parsers

    text = "source,target,source_layer,target_layer,weight,key,note\n\n"
    text += 'a,b,L,L,0.1,kept,"quoted,\nvalue"\n' * 1025
    text += "b,b,L,M,,loop,last\n"
    monkeypatch.setattr(parsers, "open", lambda *args, **kwargs: io.StringIO(text), raising=False)
    graph, _ = parsers._parse_csv_edgelist("records.csv", directed, multigraph)
    kind = (nx.MultiDiGraph if directed else nx.MultiGraph) if multigraph else (nx.DiGraph if directed else nx.Graph)
    reference = kind()
    for row in csv.DictReader(io.StringIO(text)):
        u, v = (row["source"], row["source_layer"]), (row["target"], row["target_layer"])
        reference.add_node(u, type=u[1])
        reference.add_node(v, type=v[1])
        reference.add_edge(u, v, weight=float(row["weight"] or 1.0),
                           key=row["key"], note=row["note"])
    assert graph_records(graph) == graph_records(reference)


@pytest.mark.parametrize("row,message", [
    ("a,b,L,L,bad\n", "records.csv:2: weight must be numeric"),
    ("a,b,L,L\n", "records.csv:2: CSV row does not match the header"),
    ("a,b,L,L,1,extra\n", "records.csv:2: CSV row does not match the header"),
    (" ,b,L,L,1\n", "records.csv:2: node and layer IDs must not be empty"),
])
def test_csv_preserves_existing_line_errors(monkeypatch, row, message):
    import io
    from py3plex.core import parsers

    text = "source,target,source_layer,target_layer,weight\n" + row
    monkeypatch.setattr(parsers, "open", lambda *args, **kwargs: io.StringIO(text), raising=False)
    with pytest.raises(ValueError) as error:
        parsers._parse_csv_edgelist("records.csv", False, True)
    assert str(error.value) == message


def test_bulk_storage_retains_factories_frozen_hooks_and_error_state():
    from py3plex.core.nx_compat import _add_multiedges

    graph = nx.MultiGraph()
    graph.edge_attr_dict_factory = lambda: {"factory": True}
    _add_multiedges(graph, [("a", "b", None, {"weight": 0.1})])
    assert graph.edges["a", "b", 0]["factory"]
    frozen = nx.freeze(nx.MultiGraph())
    with pytest.raises(nx.NetworkXError):
        _add_multiedges(frozen, [("a", "b", None, {})])
    assert len(frozen) == 0
    actual, reference = nx.MultiGraph(), nx.MultiGraph()
    with pytest.raises(TypeError):
        _add_multiedges(actual, [("a", "b", [], {})])
    with pytest.raises(TypeError):
        reference.add_edge("a", "b", key=[])
    assert graph_records(actual) == graph_records(reference)


def test_louvain_candidates_do_not_call_full_scorer(monkeypatch):
    import importlib
    module = importlib.import_module(
        "py3plex.algorithms.community_detection.multilayer_modularity"
    )
    net = multi_layer_network(directed=False, verbose=False)
    net.add_edges([["a", "L", "b", "L", 0.1], ["a", "M", "b", "M", 0.3]],
                  input_type="list")
    expected = module.louvain_multilayer(net, random_state=0, max_iter=1)

    def forbidden(*args, **kwargs):
        raise AssertionError("candidate full rescoring")

    monkeypatch.setattr(module, "multilayer_modularity", forbidden)
    assert module.louvain_multilayer(net, random_state=0, max_iter=1) == expected


def test_head_louvain_rounding_behavior_is_not_full_rescoring():
    """Lock HEAD's existing default, rather than claiming historical parity."""
    from py3plex.algorithms.community_detection.multilayer_modularity import (
        louvain_multilayer,
        multilayer_modularity,
    )

    net = multi_layer_network(directed=False, verbose=False)
    net.add_edges(
        [[str(i), "L", str(j), "L", 0.3]
         for i in range(3) for j in range(i, 3)],
        input_type="list",
    )
    nodes = list(net.get_nodes())
    matrix = net.get_supra_adjacency_matrix().toarray()
    assignment = dict(zip(nodes, range(len(nodes))))
    np.random.seed(0)
    # Historical full-rescoring move order, using the *same HEAD objective*
    # as the local default. Only the candidate evaluation strategy differs.
    for index in np.random.permutation(len(nodes)):
        node = nodes[index]
        current = assignment[node]
        neighbors = {other for j, other in enumerate(nodes) if matrix[index, j] > 0}
        neighbors.update(other for other in nodes
                         if other[0] == node[0] and other[1] != node[1])
        candidates = {assignment[other] for other in neighbors}
        candidates.discard(current)
        if not candidates:
            continue
        best, best_score = current, multilayer_modularity(net, assignment)
        for candidate in candidates:
            assignment[node] = candidate
            score = multilayer_modularity(net, assignment)
            if score > best_score:
                best, best_score = candidate, score
        assignment[node] = best
    mapping = {old: new for new, old in enumerate(sorted(set(assignment.values())))}
    rescored = {node: mapping[group] for node, group in assignment.items()}
    local = louvain_multilayer(net, random_state=0, max_iter=1)
    assert local == {("0", "L"): 0, ("1", "L"): 0, ("2", "L"): 0}
    assert rescored == {("0", "L"): 0, ("1", "L"): 1, ("2", "L"): 0}
    assert local != rescored


def test_explicit_cache_identity_includes_all_direct_edits_and_context(monkeypatch):
    from py3plex.dsl import Param
    from py3plex.dsl.program.cache import ProgramCache

    cache = ProgramCache()
    monkeypatch.setattr("py3plex.dsl.program.cache._global_cache", cache)
    net = multi_layer_network(directed=False, verbose=False)
    net.add_nodes([{"source": "a", "type": "L", "score": 1},
                   {"source": "b", "type": "L", "score": 2}])
    net.add_edges([["a", "L", "b", "L", 0.1]], input_type="list")
    program = Q.nodes().where(score__gt=Param.int("threshold")).compile()

    def run(threshold=0, seed=0):
        return program.execute(net, params={"threshold": threshold}, seed=seed,
                               progress=False, cache_policy="enabled")

    run()
    run()
    assert cache.statistics()["hits"] == 1
    net.core_network.graph["annotation"] = {"nested": [1]}
    run()
    net.core_network.edges[("a", "L"), ("b", "L"), 0]["weight"] = 0.3
    run()
    net.core_network.nodes[("a", "L")]["score"] = -1
    assert run().items == [("b", "L")]
    net.assign_partition({("a", "L"): 0, ("b", "L"): 1})
    run()
    net.get_partition_by_name()["a", "L"] = 1
    run()
    run(threshold=3)
    run(seed=1)
    assert cache.size() == 8
