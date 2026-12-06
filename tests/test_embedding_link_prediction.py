"""Regression tests for pre-fit graph holdouts and valid negative links."""

import copy

import networkx as nx
import numpy as np
import pytest

from py3plex.core.multinet import multi_layer_network
from py3plex.embeddings.base import EmbeddingResult
from py3plex.exceptions import EmbeddingError
from py3plex.ml.embedding import (
    Node2VecEmbedding,
    evaluate_link_prediction_model,
    split_link_prediction,
)
from py3plex.ml.embedding.evaluation import (
    build_edge_features,
    evaluate_link_prediction_embeddings,
)
from py3plex.ml.embedding.link_prediction import _sample_negatives
from py3plex.ml.embedding.trainer import EmbeddingTrainer


def _network(directed=False):
    net = multi_layer_network(directed=directed)
    net.add_nodes(
        [{"source": n, "type": layer} for layer in ("a", 2) for n in range(6)]
    )
    net.add_edges(
        [
            {
                "source": src,
                "target": dst,
                "source_type": layer,
                "target_type": layer,
                "weight": src + 2.5,
                "tag": {"value": [src]},
            }
            for layer in ("a", 2)
            for src, dst in [(0, 1), (1, 2), (2, 3), (3, 4)]
        ]
    )
    net.add_edges(
        [
            {
                "source": 0,
                "target": 1,
                "source_type": "a",
                "target_type": "a",
                "weight": 99,
            },
            {"source": 0, "target": 0, "source_type": "a", "target_type": 2},
        ]
    )
    return net


@pytest.mark.parametrize("directed", [False, True])
def test_split_removes_all_test_channels_and_preserves_input(directed):
    net = _network(directed)
    net.get_supra_adjacency_matrix()
    before = copy.deepcopy(net.core_network)
    version = net.network_version
    split = split_link_prediction(net, test_size=0.4, random_state=0)
    train = split.train_network.core_network
    assert set(train) == set(before)
    assert train.is_directed() == directed
    assert train.is_multigraph()
    assert split.train_network.numeric_core_network is None
    assert split.train_network.network_version == version + 1
    assert net.network_version == version
    assert nx.utils.graphs_equal(before, net.core_network)
    for src, dst in split.test_positive_edges:
        assert not train.has_edge(src, dst)
    for src, dst in split.train_positive_edges:
        assert train[src][dst] == before[src][dst]
    assert train.has_edge((0, "a"), (0, 2))
    negatives = split.train_negative_edges + split.test_negative_edges
    keys = [(src, dst) if directed else frozenset((src, dst)) for src, dst in negatives]
    assert len(keys) == len(set(keys))
    for src, dst in negatives:
        assert not before.has_edge(src, dst)
        assert src != dst
        assert src[1] == dst[1]
    again = split_link_prediction(net, test_size=0.4, random_state=0)
    assert again.test_positive_edges == split.test_positive_edges
    assert again.train_negative_edges == split.train_negative_edges


def test_directed_reciprocal_and_multilayer_identities_remain_distinct():
    net = _network(True)
    net.add_edges([{"source": 1, "target": 0, "source_type": "a", "target_type": "a"}])
    positives = [((0, "a"), (1, "a")), ((1, "a"), (0, "a")), ((0, 2), (1, 2))]
    split = split_link_prediction(net, positive_edges=positives, test_size=0.3)
    graph = split.train_network.core_network
    assert set(split.train_positive_edges + split.test_positive_edges) == set(positives)
    for edge in split.train_positive_edges:
        assert graph.has_edge(*edge)
    for edge in split.test_positive_edges:
        assert not graph.has_edge(*edge)
    # The reverse of an absent directed link may be a valid negative.
    split = split_link_prediction(
        net,
        positive_edges=positives,
        negative_edges=[((3, "a"), (2, "a")), ((4, "a"), (3, "a"))],
    )
    assert len(split.train_negative_edges) == 1


@pytest.mark.parametrize("directed", [False, True])
def test_parallel_target_is_fully_removed_not_just_one_edge(directed):
    net = _network(directed)
    parallel = ((0, "a"), (1, "a"))
    split = split_link_prediction(
        net,
        positive_edges=[parallel, ((2, "a"), (3, "a"))],
        negative_edges=[((0, "a"), (3, "a")), ((1, "a"), (4, "a"))],
        test_size=0.5,
        random_state=0,
    )
    assert parallel in split.test_positive_edges
    assert not split.train_network.core_network.has_edge(*parallel)
    assert net.core_network.number_of_edges(*parallel) == 2


def test_holdout_retains_new_isolates_and_plain_mixed_node_ids():
    graph = nx.Graph()
    graph.add_edges_from([(0, "b"), ("b", ("c", 1))])
    graph.add_node("isolate")
    split = split_link_prediction(graph, test_size=0.5)
    assert set(split.train_network) == set(graph)
    assert "isolate" in split.train_network
    assert any(split.train_network.degree(n) == 0 for n in (0, ("c", 1)))


def test_networkx_read_only_view_can_be_split_without_changing_source():
    graph = nx.path_graph(6)
    split = split_link_prediction(graph.subgraph(list(graph)), random_state=0)
    assert graph.number_of_edges() == 5
    assert set(split.train_network) == set(graph)
    for edge in split.test_positive_edges:
        assert not split.train_network.has_edge(*edge)


def test_cross_layer_sampling_uses_observed_pairs_without_identity_links():
    net = multi_layer_network(directed=False)
    net.add_nodes(
        [
            {"source": n, "type": layer}
            for layer in ("a", "b", "unused")
            for n in range(4)
        ]
    )
    net.add_edges(
        [
            {"source": 0, "target": 1, "source_type": "a", "target_type": "b"},
            {"source": 2, "target": 3, "source_type": "a", "target_type": "b"},
        ]
    )
    split = split_link_prediction(net)
    for src, dst in split.train_negative_edges + split.test_negative_edges:
        assert {src[1], dst[1]} == {"a", "b"}
        assert src[0] != dst[0]


@pytest.mark.parametrize(
    "kwargs,match",
    [
        ({"test_size": 0}, "test_size"),
        ({"test_size": 1}, "test_size"),
        ({"test_size": 0.99}, "training link"),
        ({"positive_edges": [7]}, "endpoint pairs"),
        ({"negative_edges": [(("a", []), (0, "a"))]}, "hashable"),
        ({"positive_edges": [((0, "a"), (1, "a")), ((1, "a"), (0, "a"))]}, "duplicate"),
        (
            {"negative_edges": [((0, "a"), (1, "a")), ((2, "a"), (4, "a"))]},
            "original graph",
        ),
        ({"negative_edges": [((0, "a"), (0, "a"))]}, "self-links"),
        ({"negative_edges": [((0, "a"), ("missing", "a"))]}, "unknown endpoint"),
        ({"negative_edges": [((0, "a"), (0, 2)), ((1, "a"), (1, 2))]}, "Identity"),
    ],
)
def test_invalid_splits_fail_explicitly(kwargs, match):
    with pytest.raises(EmbeddingError, match=match):
        split_link_prediction(_network(), **kwargs)


def test_empty_complete_and_too_small_graphs_fail_explicitly():
    for graph in (nx.Graph(), nx.path_graph(2)):
        with pytest.raises(EmbeddingError, match="positive"):
            split_link_prediction(graph)
    with pytest.raises(EmbeddingError, match="only 0 are available"):
        split_link_prediction(nx.complete_graph(4))


def test_dense_sampler_terminates_with_remaining_negatives():
    graph = nx.complete_graph(30)
    missing = [(0, i) for i in range(1, 8)]
    graph.remove_edges_from(missing)

    class RepeatingRNG:
        def choice(self, *args, **kwargs):
            return 0

        def integers(self, *args, **kwargs):
            return 0

    result = _sample_negatives(
        graph, list(graph.edges()), len(missing), False, RepeatingRNG()
    )
    assert {frozenset(edge) for edge in result} == {frozenset(edge) for edge in missing}


def test_model_is_fit_only_after_holdout_and_source_is_not_mutated():
    net = _network()
    fitted_graphs = []

    class SpyModel:
        def fit_transform(self, train):
            fitted_graphs.append(copy.deepcopy(train.core_network))
            # Even model-side mutations must not alter the original graph.
            train.core_network.nodes[(0, "a")]["new"] = True
            nodes = list(train.get_nodes())
            return EmbeddingResult(np.eye(len(nodes), dtype=np.float32), nodes, "spy")

    result = evaluate_link_prediction_model(net, SpyModel, random_state=0)
    assert len(fitted_graphs) == 1
    for edge in result["split"]["test_positive_edges"]:
        assert not fitted_graphs[0].has_edge(*edge)
    assert "new" not in net.core_network.nodes[(0, "a")]
    assert 0 <= result["roc_auc"] <= 1
    assert 0 <= result["average_precision"] <= 1


def test_real_embedding_evaluation_is_reproducible_and_direction_aware():
    net = _network(True)

    def factory():
        return Node2VecEmbedding(dimensions=3, walk_length=5, num_walks=2, seed=7)

    first = evaluate_link_prediction_model(net, factory, random_state=0)
    second = evaluate_link_prediction_model(net, factory, random_state=0)
    assert first == second
    assert first["split"]["operator"] == "concat"
    embedding = EmbeddingResult(np.array([[1, 2], [3, 4]]), ["a", "b"], "test")
    features = build_edge_features(embedding, [("a", "b"), ("b", "a")], "concatenate")
    assert not np.array_equal(features[0], features[1])
    assert build_edge_features(embedding, [], "concatenate").shape == (0, 4)


def test_directed_walk_training_does_not_reintroduce_reverse_holdout():
    net = multi_layer_network(directed=True)
    net.add_edges(
        [{"source": "a", "target": "b", "source_type": "s", "target_type": "s"}]
    )
    walks = EmbeddingTrainer(seed=0).generate_walks(
        net, walk_length=3, num_walks=1, biased=True
    )
    assert [("b", "s")] in walks
    assert all(
        net.core_network.has_edge(src, dst)
        for walk in walks
        for src, dst in zip(walk, walk[1:])
    )


def test_incompatible_or_fitted_models_and_symmetric_directed_features_fail():
    from py3plex.ml.embedding import LINEEmbedding

    with pytest.raises(EmbeddingError, match="concatenate"):
        evaluate_link_prediction_model(
            _network(True), Node2VecEmbedding, operator="hadamard"
        )
    with pytest.raises(EmbeddingError, match="directed link semantics"):
        evaluate_link_prediction_model(_network(True), LINEEmbedding)
    fitted = Node2VecEmbedding(dimensions=2, num_walks=1, walk_length=3).fit(_network())
    with pytest.raises(EmbeddingError, match="already fitted"):
        evaluate_link_prediction_model(_network(), lambda: fitted)


def test_precomputed_probe_rejects_duplicates_and_contradictory_labels():
    embedding = EmbeddingResult(np.eye(4), list("abcd"), "test")
    with pytest.raises(ValueError, match="duplicate"):
        evaluate_link_prediction_embeddings(
            embedding, [("a", "b"), ("b", "a")], [("a", "c"), ("b", "d")]
        )
    with pytest.raises(ValueError, match="overlap"):
        evaluate_link_prediction_embeddings(
            embedding, [("a", "b"), ("b", "c")], [("b", "a"), ("a", "d")]
        )


@pytest.mark.parametrize("missing", ["replicas", "finite", "dimensions"])
def test_incompatible_embedding_outputs_fail_with_domain_errors(missing):
    class BadModel:
        def fit_transform(self, train):
            nodes = list(train.get_nodes())
            if missing == "replicas":
                nodes = list(range(len(nodes)))
            matrix = np.ones((len(nodes), 0 if missing == "dimensions" else 2))
            if missing == "finite":
                matrix[:] = np.nan
            return EmbeddingResult(matrix, nodes, "bad")

    with pytest.raises(EmbeddingError, match="endpoint IDs|dimension"):
        evaluate_link_prediction_model(_network(), BadModel)
