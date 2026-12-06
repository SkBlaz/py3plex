"""Uncertainty estimation helpers.

This module provides the main helper function for estimating uncertainty
in network statistics via resampling or perturbation strategies.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional, Set, Tuple, TypeVar, Union

import inspect
import random
from threading import RLock
import numpy as np

from py3plex.core import multinet
from py3plex.robustness.perturbations import EdgeDrop, NodeDrop, compose
from py3plex.robustness.experiments import estimate_metric_distribution

from .types import ResamplingStrategy, StatSeries
from .context import get_uncertainty_config
from py3plex.core.types import NodeId
from py3plex._numeric_types import BoolArray, FloatArray, RealArray, Score

MetricSample = Union[Dict[NodeId, Score], Score, RealArray, BoolArray]
UncertaintyResult = Union[StatSeries[NodeId], StatSeries[int], float]
_Result = TypeVar("_Result")


_LEGACY_SEED_LOCK = RLock()


def estimate_uncertainty(
    network: multinet.multi_layer_network[NodeId],
    metric_fn: Callable[[multinet.multi_layer_network[NodeId]], MetricSample[NodeId]],
    *,
    n_runs: Optional[int] = None,
    resampling: Optional[ResamplingStrategy] = None,
    random_seed: Optional[int] = None,
    perturbation_params: Optional[Dict[str, Any]] = None,
    ci: float = 0.95,
) -> UncertaintyResult[NodeId]:
    """Estimate uncertainty for a network statistic.
    
    This is the main entry point for adding uncertainty to any statistic.
    It runs the metric function multiple times with different random seeds
    or network perturbations, then computes mean, std, and quantiles.
    
    Parameters
    ----------
    network : multi_layer_network
        The network to analyze.
    metric_fn : callable
        Function that computes a statistic. Must accept a network and return:
        - dict[node, float] for per-node statistics
        - float for scalar statistics
        - np.ndarray for array statistics
    n_runs : int, optional
        Number of runs for uncertainty estimation. If None, uses the
        default from the current uncertainty config.
    resampling : ResamplingStrategy, optional
        Strategy for resampling. If None, uses default from config.
    random_seed : int, optional
        Random seed for reproducibility.
    perturbation_params : dict, optional
        Parameters for perturbation strategies. For example:
        {"edge_drop_p": 0.05, "node_drop_p": 0.02}
    
    Returns
    -------
    StatSeries or float
        If metric_fn returns a dict: StatSeries with uncertainty info
        If metric_fn returns a scalar: float (mean value)
        The returned object has mean, std, and quantiles populated.
    
    Examples
    --------
    >>> from py3plex.uncertainty import estimate_uncertainty, ResamplingStrategy
    >>> from py3plex.core import multinet
    >>> 
    >>> # Create a simple network
    >>> net = multinet.multi_layer_network(directed=False)
    >>> net.add_edges([["a", "L0", "b", "L0", 1.0]], input_type="list")
    >>> 
    >>> # Define a metric function
    >>> def my_metric(network):
    ...     # Return per-node degree
    ...     degrees = {}
    ...     for node in network.get_nodes():
    ...         degrees[node] = network.core_network.degree(node)
    ...     return degrees
    >>> 
    >>> # Estimate uncertainty
    >>> result = estimate_uncertainty(
    ...     net,
    ...     my_metric,
    ...     n_runs=50,
    ...     resampling=ResamplingStrategy.PERTURBATION,
    ...     perturbation_params={"edge_drop_p": 0.1}
    ... )
    >>> result.mean  # Mean degree values
    >>> result.std   # Std deviation of degrees
    >>> result.quantiles  # Confidence intervals
    
    Notes
    -----
    - For SEED strategy: runs the metric with different random seeds
    - For PERTURBATION strategy: applies edge/node drops then recomputes
    - For BOOTSTRAP: resamples nodes/edges with replacement (not yet implemented)
    - For JACKKNIFE: leave-one-out resampling (not yet implemented)
    """
    # Get defaults from config if not specified
    cfg = get_uncertainty_config()
    if n_runs is None:
        n_runs = cfg.default_n_runs
    if resampling is None:
        resampling = cfg.default_resampling
    
    # Validate n_runs
    if n_runs <= 0:
        raise ValueError("n_runs must be positive")
    
    if not 0 < ci < 1:
        raise ValueError("ci must be between 0 and 1")

    # Initialize RNG
    rng = np.random.default_rng(random_seed)
    
    # Choose strategy
    if resampling == ResamplingStrategy.SEED:
        return _estimate_via_seeds(network, metric_fn, n_runs, rng, ci)
    elif resampling == ResamplingStrategy.PERTURBATION:
        return _estimate_via_perturbation(
            network, metric_fn, n_runs, rng, perturbation_params, ci
        )
    elif resampling == ResamplingStrategy.STRATIFIED_PERTURBATION:
        return _estimate_via_stratified_perturbation(
            network, metric_fn, n_runs, rng, perturbation_params, ci
        )
    elif resampling == ResamplingStrategy.BOOTSTRAP:
        raise NotImplementedError("Bootstrap resampling not yet implemented")
    elif resampling == ResamplingStrategy.JACKKNIFE:
        raise NotImplementedError("Jackknife resampling not yet implemented")
    else:
        raise ValueError(f"Unknown resampling strategy: {resampling}")


def _estimate_via_seeds(
    network: multinet.multi_layer_network[NodeId],
    metric_fn: Callable[[multinet.multi_layer_network[NodeId]], MetricSample[NodeId]],
    n_runs: int,
    rng: np.random.Generator,
    ci: float = 0.95,
) -> UncertaintyResult[NodeId]:
    """Run a metric with independently derived seeds."""
    samples = [
        _call_with_seed(metric_fn, (network,), int(rng.integers(0, 2**32)))
        for _ in range(n_runs)
    ]
    return _aggregate_samples(samples, ci)


def _call_with_seed(
    metric_fn: Callable[..., _Result], args: Tuple[Any, ...], seed: int
) -> _Result:
    try:
        parameters = inspect.signature(metric_fn).parameters
    except (TypeError, ValueError):
        parameters = {}

    for key in ("rng", "seed", "random_state"):
        parameter = parameters.get(key)
        if parameter is not None and parameter.kind in (
            inspect.Parameter.KEYWORD_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD
        ):
            value = np.random.default_rng(seed) if key == "rng" else seed
            return metric_fn(*args, **{key: value})

    # Restore legacy module-level streams even when a metric fails.
    with _LEGACY_SEED_LOCK:
        python_state, numpy_state = random.getstate(), np.random.get_state()
        try:
            random.seed(seed)
            np.random.seed(seed)
            return metric_fn(*args)
        finally:
            random.setstate(python_state)
            np.random.set_state(numpy_state)


def _estimate_via_perturbation(
    network: multinet.multi_layer_network[NodeId],
    metric_fn: Callable[[multinet.multi_layer_network[NodeId]], MetricSample[NodeId]],
    n_runs: int,
    rng: np.random.Generator,
    perturbation_params: Optional[Dict[str, Any]] = None,
    ci: float = 0.95,
) -> UncertaintyResult[NodeId]:
    """Estimate uncertainty via network perturbations.
    
    This strategy perturbs the network structure (drop edges/nodes) and
    recomputes the metric on each perturbed network.
    """
    # Default perturbation parameters
    params = {
        "edge_drop_p": 0.05,
        "node_drop_p": 0.0,
    }
    if perturbation_params:
        params.update(perturbation_params)
    
    # Build perturbation
    perturbations = []
    if params["edge_drop_p"] > 0:
        perturbations.append(EdgeDrop(p=params["edge_drop_p"]))
    if params["node_drop_p"] > 0:
        perturbations.append(NodeDrop(p=params["node_drop_p"]))
    
    if not perturbations:
        # No perturbation, fall back to seed strategy
        return _estimate_via_seeds(network, metric_fn, n_runs, rng, ci)
    
    if len(perturbations) == 1:
        perturbation = perturbations[0]
    else:
        perturbation = compose(*perturbations)
    
    # Use the existing estimate_metric_distribution from robustness module
    result = estimate_metric_distribution(
        network=network,
        metric_fn=metric_fn,
        perturbation=perturbation,
        n_samples=n_runs,
        random_state=int(rng.integers(0, 2**31)),
    )
    
    # Convert to StatSeries or float
    samples = result["samples"]
    return _aggregate_samples(samples, ci)


def _aggregate_samples(
    samples: List[MetricSample[NodeId]], ci: float = 0.95
) -> UncertaintyResult[NodeId]:
    """Aggregate samples into StatSeries or scalar with uncertainty info.
    
    Parameters
    ----------
    samples : list
        List of sample results. Each can be:
        - dict[node, float]: per-node values
        - float: scalar value
        - np.ndarray: array of values
    
    Returns
    -------
    StatSeries or float
        Aggregated result with mean, std, quantiles.
    """
    if not samples:
        raise ValueError("No samples to aggregate")
    
    # Check the type of the first sample
    first = samples[0]
    tail = round((1 - ci) / 2, 15)
    
    if isinstance(first, dict):
        # Per-node statistics - return StatSeries
        # Get all nodes that appear in any sample
        all_nodes: Set[NodeId] = set()
        for s in samples:
            if isinstance(s, dict):
                all_nodes.update(s.keys())
        
        index = sorted(all_nodes, key=lambda x: str(x))
        n = len(index)
        
        # Build matrix of values: (n_samples, n_nodes)
        values: FloatArray = np.zeros((len(samples), n))
        for i, sample in enumerate(samples):
            if isinstance(sample, dict):
                for j, node in enumerate(index):
                    values[i, j] = sample.get(node, 0.0)
        
        # Compute statistics
        mean = np.mean(values, axis=0)
        std = np.std(values, axis=0)
        
        lower, upper = np.quantile(values, [tail, 1 - tail], axis=0)
        
        return StatSeries(
            index=index,
            mean=mean,
            std=std,
            quantiles={tail: lower, 1 - tail: upper},
            meta={"n_samples": len(samples)},
        )
    
    elif isinstance(first, (int, float, np.number)):
        # Scalar statistics - return float (mean)
        scalar_values = np.array([float(s) for s in samples], dtype=float)
        return float(np.mean(scalar_values))
    
    elif isinstance(first, np.ndarray):
        # Array statistics - return StatSeries with integer index
        # Assume all samples have the same shape
        n = len(first)
        array_index = list(range(n))
        
        array_values = np.array([np.asarray(s) for s in samples])
        
        mean = np.mean(array_values, axis=0)
        std = np.std(array_values, axis=0)
        lower, upper = np.quantile(array_values, [tail, 1 - tail], axis=0)
        
        return StatSeries(
            index=array_index,
            mean=mean,
            std=std,
            quantiles={tail: lower, 1 - tail: upper},
            meta={"n_samples": len(samples)},
        )
    
    else:
        raise TypeError(
            f"Unsupported sample type: {type(first)}. "
            "Expected dict, float, or np.ndarray"
        )


def _estimate_via_stratified_perturbation(
    network: multinet.multi_layer_network[NodeId],
    metric_fn: Callable[[multinet.multi_layer_network[NodeId]], MetricSample[NodeId]],
    n_runs: int,
    rng: np.random.Generator,
    perturbation_params: Optional[Dict[str, Any]] = None,
    ci: float = 0.95,
) -> UncertaintyResult[NodeId]:
    """Estimate uncertainty via stratified network perturbations.
    
    This strategy perturbs the network while preserving key structural
    distributions (degree bins, layer densities, edge weight bins, layer-pair
    frequencies), reducing estimator variance.
    
    Parameters
    ----------
    network : multi_layer_network
        The network to analyze.
    metric_fn : callable
        Function that computes a statistic.
    n_runs : int
        Number of perturbation runs.
    rng : np.random.Generator
        Random number generator.
    perturbation_params : dict, optional
        Parameters including:
        - edge_drop_p: probability of dropping an edge (default: 0.05)
        - node_drop_p: probability of dropping a node (default: 0.0)
        - strata: list of stratification dimensions (default: auto-select)
        - bins: dict of bin counts per dimension (default: {})
        - target: "nodes" or "edges" (default: inferred from metric_fn result)
    
    Returns
    -------
    StatSeries or float
        Aggregated result with uncertainty info.
    """
    from .stratification import (
        StratificationSpec,
        auto_select_strata,
        compute_composite_strata,
    )

    def _with_stratification_meta(
        result: UncertaintyResult[NodeId], spec: StratificationSpec, n_strata: int
    ) -> UncertaintyResult[NodeId]:
        if isinstance(result, StatSeries):
            result.meta["stratification"] = spec.to_dict()
            result.meta["n_strata"] = n_strata
            result.meta["stratification_fallback"] = True
        return result
    
    # Default perturbation parameters
    params = {
        "edge_drop_p": 0.05,
        "node_drop_p": 0.0,
        "strata": None,  # Auto-select
        "bins": {},
        "target": None,  # Infer from metric result
    }
    if perturbation_params:
        params.update(perturbation_params)

    import copy

    fallback_rng_state = copy.deepcopy(rng.bit_generator.state)

    def _fallback_rng() -> np.random.Generator:
        fallback_rng = np.random.default_rng()
        fallback_rng.bit_generator.state = copy.deepcopy(fallback_rng_state)
        return fallback_rng
    
    # Quick check if we should fall back to regular perturbation
    if params["edge_drop_p"] == 0 and params["node_drop_p"] == 0:
        # No perturbation, fall back to seed strategy
        return _with_stratification_meta(
            _estimate_via_seeds(network, metric_fn, n_runs, _fallback_rng(), ci),
            StratificationSpec(strata=params["strata"] or []),
            0,
        )
    
    # Run once to determine target and get baseline
    baseline_result = metric_fn(network)
    
    # Infer target type
    if params["target"] is None:
        if isinstance(baseline_result, dict):
            # Assume nodes for dict results
            params["target"] = "nodes"
        else:
            params["target"] = "edges"
    
    # Auto-select strata if not specified
    if params["strata"] is None:
        params["strata"] = auto_select_strata(params["target"])
    
    # Build stratification spec
    strata_spec = StratificationSpec(
        strata=params["strata"],
        bins=params["bins"],
        seed=int(rng.integers(0, 2**31)),
    )
    
    # Try to compute strata, fall back to regular perturbation if infeasible
    try:
        strata = compute_composite_strata(network, strata_spec, params["target"])
    except Exception:
        # Stratification failed, fall back to regular perturbation
        return _with_stratification_meta(
            _estimate_via_perturbation(network, metric_fn, n_runs, _fallback_rng(), {
                "edge_drop_p": params["edge_drop_p"],
                "node_drop_p": params["node_drop_p"],
            }, ci),
            strata_spec,
            0,
        )
    
    # If no meaningful stratification, fall back. Very small strata are also
    # treated as regular perturbation because proportional allocation is too
    # noisy to be useful there.
    total_stratified_items = sum(len(items) for items in strata.values())
    if len(strata) <= 1 or total_stratified_items <= 8:
        return _with_stratification_meta(
            _estimate_via_perturbation(network, metric_fn, n_runs, _fallback_rng(), {
                "edge_drop_p": params["edge_drop_p"],
                "node_drop_p": params["node_drop_p"],
            }, ci),
            strata_spec,
            len(strata),
        )
    
    # Build perturbations for each stratum
    from py3plex.robustness.perturbations import EdgeDrop, NodeDrop, compose
    
    perturbations = []
    if params["edge_drop_p"] > 0:
        perturbations.append(EdgeDrop(p=params["edge_drop_p"]))
    if params["node_drop_p"] > 0:
        perturbations.append(NodeDrop(p=params["node_drop_p"]))
    
    if not perturbations:
        # No perturbation, fall back to seed strategy
        return _with_stratification_meta(
            _estimate_via_seeds(network, metric_fn, n_runs, _fallback_rng(), ci),
            strata_spec,
            len(strata),
        )
    
    if len(perturbations) == 1:
        perturbation = perturbations[0]
    else:
        perturbation = compose(*perturbations)
    
    # Use SeedSequence for deterministic parallel execution
    # Each stratum gets its own seed sequence
    seed_seq = np.random.SeedSequence(int(rng.integers(0, 2**31)))
    
    # Compute number of samples per stratum
    # Proportional allocation based on stratum size
    stratum_sizes = {k: len(v) for k, v in strata.items()}
    total_size = sum(stratum_sizes.values())
    
    samples_per_stratum = {}
    remaining_samples = n_runs
    
    for stratum_key in sorted(strata.keys()):
        size = stratum_sizes[stratum_key]
        # Proportional allocation
        n_stratum = max(1, int(n_runs * size / total_size))
        samples_per_stratum[stratum_key] = min(n_stratum, remaining_samples)
        remaining_samples -= samples_per_stratum[stratum_key]
    
    # Distribute any remaining samples
    if remaining_samples > 0:
        for stratum_key in sorted(strata.keys()):
            if remaining_samples == 0:
                break
            samples_per_stratum[stratum_key] += 1
            remaining_samples -= 1
    
    # Generate samples for each stratum
    # Use deterministic seed spawning for reproducibility
    stratum_seeds = seed_seq.spawn(len(strata))
    
    all_samples: List[MetricSample[NodeId]] = []
    
    for (stratum_key, stratum_items), stratum_seed_seq in zip(
        sorted(strata.items()), stratum_seeds
    ):
        n_stratum = samples_per_stratum[stratum_key]
        
        # Generate seeds for this stratum's samples
        # Convert SeedSequence to integers
        sample_seed_seqs = stratum_seed_seq.spawn(n_stratum)
        
        # Generate samples for this stratum
        for sample_seed_seq in sample_seed_seqs:
            # Create RNG from SeedSequence
            sample_rng = np.random.default_rng(sample_seed_seq)
            
            # Apply perturbation with RNG
            perturbed_net = perturbation.apply(network, sample_rng)
            
            # Compute metric on perturbed network
            try:
                sample_result = metric_fn(perturbed_net)
                all_samples.append(sample_result)
            except (ValueError, RuntimeError, ZeroDivisionError):
                # Expected errors during perturbation (empty network, disconnected graph, etc.)
                # Skip this sample and continue
                continue
            except Exception as e:
                # Unexpected error - log and skip
                import warnings
                warnings.warn(f"Unexpected error computing metric on perturbed network: {e}")
                continue
    
    # Aggregate samples
    if not all_samples:
        # All samples failed, return baseline
        if isinstance(baseline_result, dict):
            index = sorted(baseline_result.keys(), key=lambda x: str(x))
            mean = np.array([baseline_result.get(k, 0.0) for k in index])
            return StatSeries(
                index=index,
                mean=mean,
                std=np.zeros_like(mean),
                meta={
                    "n_samples": 0,
                    "stratification": strata_spec.to_dict(),
                    "n_strata": len(strata),
                }
            )
        else:
            return float(baseline_result)
    
    result = _aggregate_samples(all_samples, ci)
    
    # Add stratification metadata
    if isinstance(result, StatSeries):
        result.meta["stratification"] = strata_spec.to_dict()
        result.meta["n_strata"] = len(strata)
        
        # Optionally compute variance reduction ratio if baseline is available
        # This would require running baseline perturbation as well
        # For now, just store the stratification info
    
    return result
