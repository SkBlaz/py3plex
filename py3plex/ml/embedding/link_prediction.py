"""Static link holdouts and negative sampling for embedding evaluation."""

from __future__ import annotations

import copy
import math
from dataclasses import dataclass
from itertools import combinations, product
from typing import Any, Sequence, Tuple

import networkx as nx
import numpy as np

from py3plex.exceptions import EmbeddingError

Edge = Tuple[Any, Any]


def _edge_key(edge: Edge, directed: bool) -> Any:
    return edge if directed else frozenset(edge)


def _validate_edges(
    edges: Sequence[Edge], nodes: set, directed: bool, name: str
) -> list[Edge]:
    result = []
    seen = set()
    for edge in edges:
        try:
            pair = tuple(edge)
        except TypeError as exc:
            raise EmbeddingError(f"{name} must contain endpoint pairs.") from exc
        if isinstance(edge, (str, bytes)) or len(pair) != 2:
            raise EmbeddingError(f"{name} must contain endpoint pairs.")
        src, dst = pair
        try:
            known = src in nodes and dst in nodes
        except TypeError as exc:
            raise EmbeddingError(
                f"{name} endpoints must be hashable node IDs."
            ) from exc
        if not known:
            raise EmbeddingError(f"{name} contains an unknown endpoint: {edge!r}.")
        if src == dst:
            raise EmbeddingError(f"{name} cannot contain self-links.")
        key = _edge_key(pair, directed)
        if key in seen:
            raise EmbeddingError(f"{name} contains a duplicate link: {edge!r}.")
        seen.add(key)
        result.append(pair)
    return result


@dataclass
class LinkPredictionSplit:
    """A holdout-free training network and disjoint positive/negative splits."""

    train_network: Any
    train_positive_edges: list[Edge]
    test_positive_edges: list[Edge]
    train_negative_edges: list[Edge]
    test_negative_edges: list[Edge]
    directed: bool
    random_state: int


def _sample_negatives(
    graph: nx.Graph,
    positives: list[Edge],
    count: int,
    replicas: bool,
    rng: np.random.Generator,
) -> list[Edge]:
    directed = graph.is_directed()
    nodes = list(graph)
    groups: dict[Any, list[Any]] = {}
    for node in nodes:
        groups.setdefault(node[1] if replicas else None, []).append(node)

    layer_pairs = list(
        dict.fromkeys(
            (src[1], dst[1]) if replicas else (None, None) for src, dst in positives
        )
    )
    blocks = []
    seen = set()
    for source_layer, target_layer in layer_pairs:
        key = _edge_key((source_layer, target_layer), directed)
        if key in seen:
            continue
        seen.add(key)
        source = groups[source_layer]
        target = groups[target_layer]
        same = source_layer == target_layer
        size = len(source) * (len(source) - 1) if same else len(source) * len(target)
        if same and not directed:
            size //= 2
        if size:
            blocks.append((source, target, same, size))

    def eligible(src: Any, dst: Any) -> bool:
        if src == dst:
            return False
        if replicas and src[0] == dst[0] and src[1] != dst[1]:
            return False
        layers = (src[1], dst[1]) if replicas else (None, None)
        return _edge_key(layers, directed) in seen

    forbidden = {
        _edge_key((src, dst), directed)
        for src, dst in graph.edges()
        if eligible(src, dst)
    }
    total = sum(block[3] for block in blocks)
    if replicas:
        for source, target, same, _ in blocks:
            if not same:
                total -= len(
                    {node[0] for node in source} & {node[0] for node in target}
                )
    available = total - len(forbidden)
    if available < count:
        raise EmbeddingError(
            f"Requested {count} negative links but only {available} are available "
            "in the observed layer pairs. Supply fewer negative_edges explicitly "
            "(at least two), or choose a larger/sparser network."
        )

    weights = np.asarray([block[3] for block in blocks], dtype=float)
    weights /= weights.sum()
    selected: list[Edge] = []
    selected_keys = set()
    for _ in range(max(1000, count * 20)):
        if len(selected) == count:
            break
        source, target, same, _ = blocks[int(rng.choice(len(blocks), p=weights))]
        i = int(rng.integers(len(source)))
        j = int(rng.integers(len(target) - int(same)))
        if same and j >= i:
            j += 1
        src, dst = source[i], target[j]
        key = _edge_key((src, dst), directed)
        if eligible(src, dst) and key not in forbidden and key not in selected_keys:
            selected.append((src, dst))
            selected_keys.add(key)

    # Dense candidate spaces use a streaming reservoir instead of unbounded retries.
    remaining = count - len(selected)
    if remaining:
        reservoir: list[Edge] = []
        visited = 0
        for source, target, same, _ in blocks:
            pairs = (
                combinations(source, 2)
                if same and not directed
                else product(source, target)
            )
            for src, dst in pairs:
                key = _edge_key((src, dst), directed)
                if not eligible(src, dst) or key in forbidden or key in selected_keys:
                    continue
                visited += 1
                if len(reservoir) < remaining:
                    reservoir.append((src, dst))
                else:
                    index = int(rng.integers(visited))
                    if index < remaining:
                        reservoir[index] = (src, dst)
        selected.extend(reservoir)
    return selected


def split_link_prediction(
    network: Any,
    *,
    positive_edges: Sequence[Edge] | None = None,
    negative_edges: Sequence[Edge] | None = None,
    test_size: float = 0.3,
    random_state: int = 42,
) -> LinkPredictionSplit:
    """Split links before embedding training, without changing the input.

    Args:
        network: A py3plex network or NetworkX graph.
        positive_edges: Optional observed endpoint pairs to predict. Multilayer
            endpoints must be full ``(node, layer)`` replicas. By default, use
            all distinct non-self, non-identity links.
        negative_edges: Optional absent endpoint pairs. Otherwise sample as
            many negatives as positives, without replacement, from the full
            original graph's non-links within the observed positive layer pairs.
            Identity links between replicas remain structural context, not
            prediction targets or negatives.
        test_size: Fraction of each class reserved for testing, strictly in (0, 1).
        random_state: Seed for sampling and splitting; does not seed the embedding.

    Returns:
        Disjoint class splits and an independent training network. All parallel
        channels of each test positive are removed, preserving other edge
        attributes, direction, nodes (including new isolates), and layer IDs.
        Reciprocal directed links remain distinct targets.

    Raises:
        EmbeddingError: Invalid links, insufficient examples, or too few non-links.

    Notes:
        This is a static transductive protocol, not temporal or inductive
        evaluation. Splitting may disconnect the training graph. Node attributes
        are retained; callers must exclude attributes derived from test labels.
    """
    if isinstance(test_size, bool) or not isinstance(test_size, (int, float)):
        raise EmbeddingError("test_size must be a fraction strictly between 0 and 1.")
    if not 0 < test_size < 1:
        raise EmbeddingError("test_size must be a fraction strictly between 0 and 1.")
    graph = (
        network
        if isinstance(network, nx.Graph)
        else getattr(network, "core_network", None)
    )
    if not isinstance(graph, nx.Graph):
        raise EmbeddingError("Expected a py3plex network or NetworkX graph.")
    directed = graph.is_directed()
    nodes = set(graph)
    replicas = not isinstance(network, nx.Graph) and all(
        isinstance(node, tuple) and len(node) == 2 for node in nodes
    )

    def target(src: Any, dst: Any) -> bool:
        return src != dst and not (replicas and src[0] == dst[0] and src[1] != dst[1])

    if positive_edges is None:
        unique: dict[Any, Edge] = {}
        for src, dst in graph.edges():
            if target(src, dst):
                unique.setdefault(_edge_key((src, dst), directed), (src, dst))
        positives = list(unique.values())
    else:
        positives = _validate_edges(positive_edges, nodes, directed, "positive_edges")
    if len(positives) < 2:
        raise EmbeddingError("At least two distinct positive links are required.")
    for src, dst in positives:
        if not graph.has_edge(src, dst):
            raise EmbeddingError(
                f"Positive link {(src, dst)!r} is absent from the graph."
            )
        if not target(src, dst):
            raise EmbeddingError(
                "Identity coupling links cannot be prediction targets."
            )

    rng = np.random.default_rng(random_state)
    negatives = (
        _sample_negatives(graph, positives, len(positives), replicas, rng)
        if negative_edges is None
        else _validate_edges(negative_edges, nodes, directed, "negative_edges")
    )
    if len(negatives) < 2:
        raise EmbeddingError("At least two distinct negative links are required.")
    for src, dst in negatives:
        if not target(src, dst):
            raise EmbeddingError("Identity coupling links cannot be negative examples.")
        if graph.has_edge(src, dst):
            raise EmbeddingError(
                f"Negative link {(src, dst)!r} exists in the original graph."
            )

    def split(edges: list[Edge]) -> tuple[list[Edge], list[Edge]]:
        test_count = math.ceil(len(edges) * test_size)
        if test_count >= len(edges):
            raise EmbeddingError(
                "test_size must leave at least one training link per class."
            )
        order = rng.permutation(len(edges))
        return (
            [edges[int(i)] for i in order[test_count:]],
            [edges[int(i)] for i in order[:test_count]],
        )

    train_pos, test_pos = split(positives)
    train_neg, test_neg = split(negatives)
    train_network = copy.deepcopy(
        network.copy() if isinstance(network, nx.Graph) else network
    )
    train_graph = (
        train_network if isinstance(network, nx.Graph) else train_network.core_network
    )
    for src, dst in test_pos:
        if train_graph.is_multigraph():
            for key in list(train_graph[src][dst]):
                train_graph.remove_edge(src, dst, key)
        else:
            train_graph.remove_edge(src, dst)
    if not isinstance(network, nx.Graph):
        train_network._bump_version()
        train_network.embedding = None
        if hasattr(train_network, "_cached_capabilities"):
            del train_network._cached_capabilities
    return LinkPredictionSplit(
        train_network, train_pos, test_pos, train_neg, test_neg, directed, random_state
    )
