"""Experiment functions for robustness analysis on multilayer networks.

This module provides functions for estimating metric distributions under
perturbations and analyzing centrality robustness.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Callable, Dict, Generic, List, Optional, Set, Tuple, TypedDict, TypeVar, Union, Hashable

import numpy as np

from py3plex.core import multinet
from py3plex.core.types import NodeId
from py3plex._numeric_types import Score, FloatArray
from .perturbations import Perturbation

# Type aliases
_MetricKey = TypeVar("_MetricKey", bound=Hashable)
MetricScalar = Score
MetricDict = Dict[_MetricKey, Score]
MetricValue = Union[MetricScalar, MetricDict[_MetricKey]]


class MetricSummary(TypedDict):
    mean: float
    std: float
    ci95: Tuple[float, float]


class NodeSummary(TypedDict):
    mean: float
    std: float


class RankStability(TypedDict):
    kendall_tau_mean: Optional[float]
    kendall_tau_std: Optional[float]


if TYPE_CHECKING:
    class MetricDistribution(TypedDict, Generic[_MetricKey]):
        samples: List[MetricValue[_MetricKey]]
        summary: Union[MetricSummary, Dict[_MetricKey, MetricSummary]]

    class CentralityRobustness(TypedDict, Generic[NodeId]):
        samples: List[Dict[NodeId, Score]]
        node_stats: Dict[NodeId, NodeSummary]
        rank_stability: RankStability
else:
    MetricDistribution = Dict[str, Union[
        List[MetricValue[_MetricKey]], MetricSummary, Dict[_MetricKey, MetricSummary]
    ]]
    CentralityRobustness = Dict[str, Union[
        List[Dict[NodeId, Score]], Dict[NodeId, NodeSummary], RankStability
    ]]

# Optional scipy import for Kendall tau
try:
    from scipy.stats import kendalltau
    _KENDALLTAU_AVAILABLE = True
except ImportError:
    kendalltau = None
    _KENDALLTAU_AVAILABLE = False


def estimate_metric_distribution(
    network: multinet.multi_layer_network[NodeId],
    metric_fn: Callable[[multinet.multi_layer_network[NodeId]], MetricValue[_MetricKey]],
    perturbation: Perturbation,
    n_samples: int = 100,
    random_state: int | None = None,
) -> MetricDistribution[_MetricKey]:
    """Estimate the distribution of a metric under random perturbations.

    Args
    ----
    network : multi_layer_network
        Original multilayer network.
    metric_fn : callable
        Function that computes a metric on a network.
        It must accept a multi_layer_network and return either:
          - a scalar float, or
          - a dict[str, float] mapping metric names to scalar values.
    perturbation : Perturbation
        Perturbation to apply at each sample.
    n_samples : int
        Number of perturbed samples.
    random_state : int or None
        Optional seed for reproducibility.

    Returns
    -------
    result : dict
        If metric_fn returns floats::

            {
              "samples": list[float],
              "summary": {
                "mean": float,
                "std": float,
                "ci95": (low, high),
              },
            }

        If metric_fn returns dicts::

            {
              "samples": list[dict[str, float]],
              "summary": {
                metric_name: {
                  "mean": float,
                  "std": float,
                  "ci95": (low, high),
                },
                ...
              },
            }

    Raises
    ------
    ValueError
        If n_samples <= 0.

    Notes
    -----
    - 95% CI is computed as empirical 2.5th and 97.5th percentiles.
    - This function does not modify the input network.
    """
    if n_samples <= 0:
        raise ValueError("n_samples must be positive")

    rng = np.random.default_rng(random_state)
    samples: List[MetricValue[_MetricKey]] = []

    for _ in range(n_samples):
        perturbed = perturbation.apply(network, rng)
        value = metric_fn(perturbed)
        samples.append(value)

    # Determine if scalar or dict
    if samples and isinstance(samples[0], dict):
        # Dict case
        summary: Dict[_MetricKey, MetricSummary] = {}
        all_keys: Set[_MetricKey] = set()
        for s in samples:
            if isinstance(s, dict):
                all_keys.update(s.keys())

        for key in all_keys:
            vals: FloatArray = np.array([s.get(key, 0.0) if isinstance(s, dict) else 0.0
                            for s in samples], dtype=float)
            summary[key] = {
                "mean": float(np.mean(vals)),
                "std": float(np.std(vals)),
                "ci95": (
                    float(np.percentile(vals, 2.5)),
                    float(np.percentile(vals, 97.5)),
                ),
            }

        return {
            "samples": samples,
            "summary": summary,
        }
    else:
        # Scalar case
        vals = np.array([float(s) for s in samples], dtype=float)
        return {
            "samples": [float(s) for s in samples],
            "summary": {
                "mean": float(np.mean(vals)),
                "std": float(np.std(vals)),
                "ci95": (
                    float(np.percentile(vals, 2.5)),
                    float(np.percentile(vals, 97.5)),
                ),
            },
        }


def centrality_robustness(
    network: multinet.multi_layer_network[NodeId],
    centrality_fn: Callable[[multinet.multi_layer_network[NodeId]], Dict[NodeId, Score]],
    perturbation: Perturbation,
    n_samples: int = 100,
    random_state: int | None = None,
) -> CentralityRobustness[NodeId]:
    """Analyze robustness of a node centrality measure under perturbations.

    Parameters
    ----------
    network : multi_layer_network
        Original network.
    centrality_fn : callable
        Function that computes centrality for each node.
        Must return a dict[node_id, float].
    perturbation : Perturbation
        Perturbation to apply at each sample.
    n_samples : int
        Number of perturbed samples.
    random_state : int or None
        Seed for reproducibility.

    Returns
    -------
    result : dict
        ::

            {
              "samples": list[Dict[node, float]],
              "node_stats": {
                 node: {
                    "mean": float,
                    "std": float,
                 },
                 ...
              },
              "rank_stability": {
                 "kendall_tau_mean": float or None,
                 "kendall_tau_std": float or None,
              },
            }

    Raises
    ------
    ValueError
        If n_samples <= 0.

    Notes
    -----
    - Baseline centrality is computed on the original network.
    - For each perturbed network, centrality is recomputed and aligned
      to the same node set as baseline (missing nodes are treated as 0).
    - Rank stability is measured via Kendall tau between the baseline ranking
      and each perturbed ranking. If scipy is not available, rank_stability
      values are set to None.
    """
    if n_samples <= 0:
        raise ValueError("n_samples must be positive")

    rng = np.random.default_rng(random_state)

    # Compute baseline centrality
    c0 = centrality_fn(network)
    nodes = sorted(c0.keys(), key=lambda x: str(x))  # Consistent ordering
    baseline_vals: FloatArray = np.array([c0[n] for n in nodes], dtype=float)

    samples: List[Dict[NodeId, Score]] = []
    tau_values: list[float] = []

    for _ in range(n_samples):
        perturbed = perturbation.apply(network, rng)
        c = centrality_fn(perturbed)
        samples.append(c)

        # Build aligned values for this sample
        sample_vals: FloatArray = np.array([c.get(n, 0.0) for n in nodes], dtype=float)

        # Compute Kendall tau if available
        if _KENDALLTAU_AVAILABLE and kendalltau is not None:
            # Handle edge case where all values are the same
            if np.std(baseline_vals) > 0 and np.std(sample_vals) > 0:
                tau, _ = kendalltau(baseline_vals, sample_vals)
                if not np.isnan(tau):
                    tau_values.append(float(tau))

    # Build node_stats
    node_stats: Dict[NodeId, NodeSummary] = {}
    for node in nodes:
        vals = [c.get(node, 0.0) for c in samples]
        vals_arr: FloatArray = np.array(vals, dtype=float)
        node_stats[node] = {
            "mean": float(np.mean(vals_arr)),
            "std": float(np.std(vals_arr)),
        }

    # Build rank_stability
    if tau_values:
        tau_arr = np.array(tau_values, dtype=float)
        rank_stability: RankStability = {
            "kendall_tau_mean": float(np.mean(tau_arr)),
            "kendall_tau_std": float(np.std(tau_arr)),
        }
    else:
        rank_stability = {
            "kendall_tau_mean": None,
            "kendall_tau_std": None,
        }

    return {
        "samples": samples,
        "node_stats": node_stats,
        "rank_stability": rank_stability,
    }
