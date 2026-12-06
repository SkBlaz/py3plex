"""Embedding evaluation utilities."""

from __future__ import annotations

from typing import Any, Callable, Sequence

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    adjusted_rand_score,
    average_precision_score,
    f1_score,
    normalized_mutual_info_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split

from py3plex.embeddings.base import EmbeddingResult
from py3plex.exceptions import EmbeddingError

from .link_prediction import _edge_key, _validate_edges, split_link_prediction


def edge_operator(
    u: np.ndarray, v: np.ndarray, operator: str = "hadamard"
) -> np.ndarray:
    """Combine two node embeddings into an edge feature vector."""
    op = operator.lower()
    if op == "hadamard":
        return np.asarray(u * v)
    if op == "average":
        return np.asarray((u + v) * 0.5)
    if op == "weighted_l1":
        return np.asarray(np.abs(u - v))
    if op == "weighted_l2":
        return np.asarray((u - v) ** 2)
    if op == "cosine":
        denom = max(float(np.linalg.norm(u) * np.linalg.norm(v)), 1e-12)
        return np.asarray([float(np.dot(u, v) / denom)], dtype=np.float32)
    if op in {"concat", "concatenate"}:
        return np.concatenate([u, v])
    raise ValueError(
        f"Unknown edge operator '{operator}'. Expected one of: "
        "hadamard, average, weighted_l1, weighted_l2, cosine, concat (concatenate)."
    )


def build_edge_features(
    embedding: EmbeddingResult,
    edges: Sequence[tuple[Any, Any]],
    operator: str = "hadamard",
) -> np.ndarray:
    """Build edge feature matrix from an embedding and edge list."""
    rows: list[np.ndarray] = []
    for src, dst in edges:
        rows.append(
            edge_operator(
                embedding.get_embedding(src),
                embedding.get_embedding(dst),
                operator=operator,
            )
        )
    if not rows:
        dim = edge_operator(
            np.zeros(embedding.dim), np.zeros(embedding.dim), operator
        ).size
        return np.empty((0, dim), dtype=np.float32)
    features = np.vstack(rows).astype(np.float32, copy=False)
    if not np.isfinite(features).all():
        raise ValueError("Edge features must contain only finite values.")
    return features


def evaluate_link_prediction_embeddings(
    embedding: EmbeddingResult,
    positive_edges: Sequence[tuple[Any, Any]],
    negative_edges: Sequence[tuple[Any, Any]],
    operator: str = "hadamard",
    random_state: int = 42,
    *,
    directed: bool = False,
) -> dict[str, float]:
    """Probe precomputed embeddings, without guaranteeing a graph holdout.

    The caller must fit embeddings without test links. Prefer
    ``evaluate_link_prediction_model`` to split the graph before fitting.
    Duplicate or contradictory labels are rejected, respecting ``directed``.
    Existing symmetric operators do not encode direction; use ``concatenate``
    for directed probes.
    """
    if len(positive_edges) < 2 or len(negative_edges) < 2:
        raise ValueError("Both positive and negative edges require at least two links.")
    try:
        nodes = set(embedding.item_ids)
        positive_edges = _validate_edges(
            positive_edges, nodes, directed, "positive_edges"
        )
        negative_edges = _validate_edges(
            negative_edges, nodes, directed, "negative_edges"
        )
    except EmbeddingError as exc:
        raise ValueError(str(exc)) from exc
    if {_edge_key(edge, directed) for edge in positive_edges} & {
        _edge_key(edge, directed) for edge in negative_edges
    }:
        raise ValueError("Positive and negative edges must not overlap.")
    pos_X = build_edge_features(embedding, positive_edges, operator=operator)
    neg_X = build_edge_features(embedding, negative_edges, operator=operator)
    X = np.vstack([pos_X, neg_X]).astype(np.float32, copy=False)
    y = np.concatenate(
        [
            np.ones(len(pos_X), dtype=np.int32),
            np.zeros(len(neg_X), dtype=np.int32),
        ]
    )
    if len(np.unique(y)) < 2:
        raise ValueError(
            "Both positive and negative edges are required for evaluation."
        )
    X_train, X_test, y_train, y_test = train_test_split(
        X,
        y,
        test_size=0.3,
        random_state=random_state,
        stratify=y,
    )
    clf = LogisticRegression(max_iter=1000, random_state=random_state)
    clf.fit(X_train, y_train)
    y_score = clf.predict_proba(X_test)[:, 1]
    return {
        "roc_auc": float(roc_auc_score(y_test, y_score)),
        "average_precision": float(average_precision_score(y_test, y_score)),
    }


def evaluate_link_prediction_model(
    network: Any,
    model_factory: Callable[[], Any],
    *,
    positive_edges: Sequence[tuple[Any, Any]] | None = None,
    negative_edges: Sequence[tuple[Any, Any]] | None = None,
    test_size: float = 0.3,
    operator: str | None = None,
    random_state: int = 42,
) -> dict[str, Any]:
    """Evaluate a fresh embedding model on a pre-fit static link holdout.

    Args:
        network: A py3plex network or NetworkX graph; never modified.
        model_factory: Returns a fresh, unfitted model implementing
            ``fit_transform(network) -> EmbeddingResult``. Set its seed explicitly
            for reproducible embeddings; it must use only the supplied network.
        positive_edges: Observed endpoint pairs to predict; see
            ``split_link_prediction`` for replica and coupling semantics.
        negative_edges: Absent endpoint pairs, or None for automatic sampling.
        test_size: Fraction held out independently from each class.
        operator: Edge operator. Defaults to ordered concatenation for directed
            graphs and Hadamard for undirected graphs. Symmetric operators are
            rejected for directed evaluation.
        random_state: Sampling, split, and logistic probe seed.

    Returns:
        ROC-AUC, average precision, and an auditable ``split`` containing all
        four edge partitions, seed, direction, and the actual feature operator.

    Raises:
        EmbeddingError: Invalid split, model, or incompatible embedding output.

    Notes:
        Graph holdouts cannot prevent leakage from target-derived node attributes
        or custom models that consult external/full-graph state. The training
        graph may be disconnected; choose an embedding that supports isolates.
    """
    split = split_link_prediction(
        network,
        positive_edges=positive_edges,
        negative_edges=negative_edges,
        test_size=test_size,
        random_state=random_state,
    )
    op = (
        operator
        if operator is not None
        else ("concat" if split.directed else "hadamard")
    )
    if split.directed and op.lower() not in {"concat", "concatenate"}:
        raise EmbeddingError(
            "Directed evaluation requires the concatenate edge operator."
        )
    try:
        edge_operator(np.zeros(1), np.zeros(1), op)
    except ValueError as exc:
        raise EmbeddingError(str(exc)) from exc
    if not callable(model_factory):
        raise EmbeddingError(
            "model_factory must return a fresh, unfitted embedding model."
        )
    model = model_factory()
    if not callable(getattr(model, "fit_transform", None)):
        raise EmbeddingError("The model must implement fit_transform(network).")
    if any(
        getattr(model, attr, None) is not None
        for attr in ("_result", "_state_result", "_node_result")
    ):
        raise EmbeddingError("model_factory returned an already fitted model.")
    if split.directed:
        from .line import LINEEmbedding
        from .multiplex import MELLEmbedding, MNEEmbedding, SupraSpectralEmbedding
        from .netmf import NetMFEmbedding

        if isinstance(
            model,
            (
                LINEEmbedding,
                NetMFEmbedding,
                SupraSpectralEmbedding,
                MNEEmbedding,
                MELLEmbedding,
            ),
        ):
            raise EmbeddingError(
                "This embedding backend does not preserve directed link semantics. "
                "Use Node2Vec/DeepWalk/MetaPath2Vec or a direction-preserving custom model."
            )
    embedding = model.fit_transform(split.train_network)
    if not isinstance(embedding, EmbeddingResult):
        raise EmbeddingError("fit_transform must return an EmbeddingResult.")
    if embedding.dim == 0:
        raise EmbeddingError("Embedding must have at least one feature dimension.")

    def features(positives, negatives):
        try:
            X = np.vstack(
                [
                    build_edge_features(embedding, positives, op),
                    build_edge_features(embedding, negatives, op),
                ]
            )
        except (KeyError, ValueError) as exc:
            raise EmbeddingError(
                f"Embedding must provide finite vectors for all endpoint IDs: {exc}"
            ) from exc
        y = np.concatenate([np.ones(len(positives)), np.zeros(len(negatives))])
        return X, y

    X_train, y_train = features(split.train_positive_edges, split.train_negative_edges)
    X_test, y_test = features(split.test_positive_edges, split.test_negative_edges)
    clf = LogisticRegression(max_iter=1000, random_state=random_state)
    clf.fit(X_train, y_train)
    scores = clf.predict_proba(X_test)[:, 1]
    return {
        "roc_auc": float(roc_auc_score(y_test, scores)),
        "average_precision": float(average_precision_score(y_test, scores)),
        "split": {
            "train_positive_edges": split.train_positive_edges,
            "test_positive_edges": split.test_positive_edges,
            "train_negative_edges": split.train_negative_edges,
            "test_negative_edges": split.test_negative_edges,
            "random_state": random_state,
            "directed": split.directed,
            "operator": op,
        },
    }


def evaluate_link_prediction(
    y_true: Sequence[int],
    y_score: Sequence[float],
) -> float:
    """Evaluate link prediction with ROC-AUC."""
    return float(roc_auc_score(y_true, y_score))


def evaluate_node_classification(
    X: np.ndarray,
    y: Sequence[int],
    test_size: float = 0.3,
    random_state: int = 42,
) -> float:
    """Evaluate node classification with macro-F1."""
    report = evaluate_node_classification_report(
        X,
        y,
        test_size=test_size,
        random_state=random_state,
    )
    return float(report["macro_f1"])


def evaluate_node_classification_report(
    X: np.ndarray,
    y: Sequence[int],
    test_size: float = 0.3,
    random_state: int = 42,
) -> dict[str, float]:
    """Evaluate node classification with linear probe metrics."""
    try:
        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=test_size, random_state=random_state, stratify=y
        )
    except ValueError:
        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=test_size, random_state=random_state, stratify=None
        )
    clf = LogisticRegression(max_iter=1000, random_state=random_state)
    clf.fit(X_train, y_train)
    pred = clf.predict(X_test)
    return {
        "accuracy": float(accuracy_score(y_test, pred)),
        "micro_f1": float(f1_score(y_test, pred, average="micro")),
        "macro_f1": float(f1_score(y_test, pred, average="macro")),
    }


def evaluate_clustering(
    y_true: Sequence[int],
    y_pred: Sequence[int],
) -> dict:
    """Evaluate clustering with NMI and ARI."""
    return {
        "NMI": float(normalized_mutual_info_score(y_true, y_pred)),
        "ARI": float(adjusted_rand_score(y_true, y_pred)),
    }
