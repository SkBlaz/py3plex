"""Layer-aware analysis and computed-column filtering for the DSL."""

from __future__ import annotations

import copy
import logging
from collections import Counter
from typing import Any

import networkx as nx

from .ast import SelectStmt, Target
from .context import DSLExecutionContext
from .errors import DslExecutionError


def filter_computed(
    items: list[Any],
    attributes: dict,
    select: SelectStmt,
    network: Any,
    graph: Any,
    params: dict | None,
) -> list[Any]:
    """Apply result filters without writing computed values to graph nodes."""
    from .executor import (
        _evaluate_conditions,
        _get_attribute_value,
        _get_item_key,
        _safe_eval_expr,
    )

    positions = {id(item): index for index, item in enumerate(items)}
    for spec in select.post_filters or []:
        if spec.get("type") not in ("computed", "expression"):
            continue
        retained = []
        for item in items:
            index = positions[id(item)]
            row = dict(graph.nodes[item]) if item in graph else {}
            row.update(id=item, node=item)
            if select.target == Target.NODES and isinstance(item, tuple):
                row.update(id=item[0], node=item[0], layer=item[1])
                row.setdefault("degree", graph.degree(item))
            elif select.target == Target.EDGES:
                for name in (
                    "weight",
                    "source_layer",
                    "target_layer",
                    "src_degree",
                    "dst_degree",
                ):
                    row[name] = _get_attribute_value(item, name, network, graph)
            for name, values in attributes.items():
                value = (
                    values.get(_get_item_key(item))
                    if isinstance(values, dict)
                    else (values[index] if index < len(values) else None)
                )
                if isinstance(value, dict) and "mean" in value:
                    value = value["mean"]
                row[name] = value
            if spec["type"] == "computed":
                accepted = _evaluate_conditions(
                    row, spec["conditions"], network, graph, params
                )
            else:
                try:
                    accepted = _safe_eval_expr(spec["expr"], row)
                except (ValueError, KeyError, TypeError):
                    accepted = False
            if accepted:
                retained.append(item)
        items = retained
    return items


def _centrality(graph: Any, measure: str, weight: str | None, **kwargs: Any) -> dict:
    functions = {
        "pagerank": nx.pagerank,
        "degree_centrality": nx.degree_centrality,
        "betweenness_centrality": nx.betweenness_centrality,
        "closeness_centrality": nx.closeness_centrality,
    }
    if measure not in functions:
        raise DslExecutionError(f"Unknown centrality {measure!r}: {list(functions)}")
    if not graph:
        return {}
    if measure == "degree_centrality":
        return functions[measure](graph, **kwargs)
    key = "distance" if measure == "closeness_centrality" else "weight"
    return functions[measure](graph, **{key: weight}, **kwargs)


def layer_centrality(
    context: DSLExecutionContext,
    measure: str = "pagerank",
    weight: str | None = "weight",
    **kwargs: Any,
) -> dict[Any, float]:
    """Compute centrality independently on each selected layer's full topology.

    Missing weights use NetworkX defaults. Directed arcs and parallel channels
    are retained. Degree centrality counts all incident channels.
    """
    graph = context.graph.core_network
    layers = dict.fromkeys(node[1] for node in graph)
    values = {}
    for layer in layers:
        if context.current_layers is not None and str(layer) not in {
            str(value) for value in context.current_layers
        }:
            continue
        subgraph = graph.subgraph(node for node in graph if node[1] == layer)
        values.update(_centrality(subgraph, measure, weight, **kwargs))
    return {node: values[node] for node in context.current_nodes if node in values}


def collapsed_centrality(
    context: DSLExecutionContext,
    measure: str = "pagerank",
    weight: str | None = "weight",
    **kwargs: Any,
) -> dict[Any, float]:
    """Centrality on mean-weight collapsed intralayer edges.

    Sum parallel channels within each layer, then average over layers in which
    that endpoint pair occurs (absent layers are not zero observations).
    Preserve direction and isolated physical nodes; exclude interlayer edges.
    """
    source = context.graph.core_network
    selected = (
        set(context.current_layers) if context.current_layers is not None else None
    )
    nodes = [n for n in source if selected is None or str(n[1]) in selected]
    graph = nx.DiGraph() if source.is_directed() else nx.Graph()
    graph.add_nodes_from(n[0] for n in nodes)
    by_pair = {}
    for u, v, data in source.subgraph(nodes).edges(data=True):
        if u[1] != v[1]:
            continue
        pair = (u[0], v[0]) if source.is_directed() else frozenset((u[0], v[0]))
        entry = by_pair.setdefault(pair, {"ends": (u[0], v[0]), "layers": {}})
        layers = entry["layers"]
        layers[u[1]] = layers.get(u[1], 0.0) + (
            float(data.get(weight, 1.0)) if weight is not None else 1.0
        )
    for entry in by_pair.values():
        weights = entry["layers"].values()
        graph.add_edge(*entry["ends"], weight=sum(weights) / len(weights))
    values = _centrality(graph, measure, "weight", **kwargs)
    return {
        node: values[node[0]] for node in context.current_nodes if node[0] in values
    }


def node_attribute(context: DSLExecutionContext, name: str) -> dict[Any, Any]:
    """Expose an existing node attribute as a computed result column."""
    return {
        node: context.graph.core_network.nodes[node].get(name)
        for node in context.current_nodes
    }


def top_community_nodes(partition: dict, k: int) -> set[Any]:
    """Select exactly k largest communities; ties retain partition encounter order."""
    sizes = Counter(partition.values())
    labels = set(sorted(sizes, key=lambda label: -sizes[label])[:k])
    return {node for node, label in partition.items() if label in labels}


def _scoped_network(network: Any, graph: Any) -> Any:
    """Copy a topology without inheriting cached encodings of the source graph."""
    scoped = copy.copy(network)
    scoped.core_network = graph.copy()
    scoped.numeric_core_network = None
    scoped.node_order_in_matrix = None
    scoped.__dict__.pop("_cached_capabilities", None)
    return scoped


def execute_layer_communities(
    network: Any,
    select: SelectStmt,
    params: dict | None,
    progress: bool,
    provenance_builder: Any,
    provenance_record: Any,
) -> Any:
    """Execute independent partitions/UQ on selected layers without source writes."""
    from .ast import ComputeItem
    from .community_uq import _get_community_function, execute_community_with_uq
    from .executor import _execute_select, _resolve_active_layers

    if select.target != Target.NODES:
        raise DslExecutionError("Layer community detection requires Q.nodes().")
    config = dict(select.community_config)
    config.pop("scope", None)
    method = config.pop("method", "leiden")
    config.pop("partition_name", None)
    seed = config.pop("random_state", 0)
    top_k = config.pop("top_k", 2)
    if not isinstance(top_k, int) or isinstance(top_k, bool) or top_k <= 0:
        raise DslExecutionError("Community top_k must be a positive integer.")
    active = _resolve_active_layers(select, network)
    graph = network.core_network
    layers = list(
        dict.fromkeys(n[1] for n in graph if active is None or str(n[1]) in active)
    )
    local = _scoped_network(network, graph.subgraph(n for n in graph if n[1] in layers))
    summaries = {}
    for index, layer in enumerate(layers):
        if progress:
            logging.getLogger(__name__).info(
                "Community layer %s (%s/%s)", layer, index + 1, len(layers)
            )
        scoped = _scoped_network(
            local, graph.subgraph(n for n in graph if n[1] == layer)
        )
        uq = select.uq_config
        if uq is not None:
            partition, samples = execute_community_with_uq(
                scoped,
                method,
                uq.method or "seed",
                uq.n_samples,
                seed=uq.seed if uq.seed is not None else seed,
                noise_model=uq.kwargs.get("noise_model"),
                store=uq.kwargs.get("store", "sketch"),
                progress=progress,
                top_k=top_k,
                **config,
            )
            probability = samples.meta["top_community_probability"]
            summaries[layer] = {
                "stability": samples.stability_summary(),
                "community_sizes": samples.meta["community_sizes"],
            }
            uncertainty = {
                node: (
                    float(samples.membership_entropy[i]),
                    float(samples.p_max_membership[i]),
                )
                for i, node in enumerate(samples.node_ids)
            }
        else:
            partition = (
                _get_community_function(method)(scoped, seed=seed, **config)
                if scoped.core_network.number_of_edges()
                else {node: i for i, node in enumerate(scoped.core_network)}
            )
            winners = top_community_nodes(partition, top_k)
            probability = {node: float(node in winners) for node in partition}
            uncertainty = dict.fromkeys(partition, (0.0, 1.0))
            summaries[layer] = {
                "community_sizes": [list(Counter(partition.values()).values())]
            }
        sizes = Counter(partition.values())
        for node, label in partition.items():
            local.core_network.nodes[node].update(
                community_id=(layer, label),
                community_size=sizes[label],
                top_community_probability=probability.get(node, 0.0),
                community_entropy=uncertainty[node][0],
                community_confidence=uncertainty[node][1],
            )
    submitted = copy.deepcopy(select)
    submitted.community_config = None
    submitted.uq_config = None
    for item in submitted.compute:
        if item.uncertainty_explicit is None:
            item.uncertainty = False
            item.uncertainty_explicit = False
    for name in (
        "community_id",
        "community_size",
        "top_community_probability",
        "community_entropy",
        "community_confidence",
    ):
        submitted.compute.insert(
            0, ComputeItem("node_attribute", alias=name, operator_params={"name": name})
        )
    result = _execute_select(
        local,
        submitted,
        params,
        progress,
        provenance_builder=provenance_builder,
        provenance_record=provenance_record,
    )
    result.meta["community_detection"] = {
        "scope": "per_layer",
        "method": method,
        "layers": summaries,
        "top_k": top_k,
        "ties": "partition encounter order",
        "n_samples": select.uq_config.n_samples if select.uq_config else 1,
        "seed": (
            select.uq_config.seed
            if select.uq_config and select.uq_config.seed is not None
            else seed
        ),
    }
    return result


def register_analysis_operators() -> None:
    """Register reusable native analysis operators."""
    from .operator_registry import register_operator

    for function in (layer_centrality, collapsed_centrality, node_attribute):
        register_operator(
            function.__name__,
            function,
            description=function.__doc__,
            category="analysis",
        )
