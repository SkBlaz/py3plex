"""Generate the book's constructed examples, tables, figures and run manifest.

Run from a checkout: python scripts/book_companion.py
No data download, layout computation during loading, or empirical claims.
"""

import argparse
import csv
import hashlib
import importlib.metadata
import itertools
import json
import math
import os
from pathlib import Path
import platform
import subprocess
import sys
import textwrap
import time
import tracemalloc
from typing import Any, Dict, Iterable, List, Optional, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch
import networkx as nx
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from py3plex.core.multinet import multi_layer_network
from py3plex.dsl import L, Q
from py3plex.dsl.registry import measure_registry
from py3plex.dsl.warnings import suppress_warnings

STATIONS = ("A", "B", "C", "D", "E")
LAYERS = ("metro", "bus", "walk")
SEED = 42


def commuter_network() -> multi_layer_network:
    """Construct five stations in three modes; costs are minutes."""
    net = multi_layer_network(directed=False, verbose=False)
    net.add_nodes(
        [{"source": station, "type": layer} for layer in LAYERS for station in STATIONS]
    )
    routes = {
        "metro": [("A", "B", 4), ("B", "C", 4), ("C", "D", 4), ("D", "E", 4)],
        "bus": [("A", "C", 9), ("C", "E", 9), ("B", "D", 9)],
        "walk": [("A", "B", 12), ("B", "C", 12), ("C", "D", 12), ("D", "E", 12)],
    }
    edges = []
    for layer, records in routes.items():
        for source, target, minutes in records:
            edges.append(
                {
                    "source": source,
                    "target": target,
                    "source_type": layer,
                    "target_type": layer,
                    "time_min": minutes,
                    "capacity_per_hour": 1000 if layer == "metro" else 200,
                    "cost_min": float(minutes),
                    "type": "route",
                    "weight": 1.0,
                }
            )
    for station in STATIONS:
        for left, right in itertools.combinations(LAYERS, 2):
            edges.append(
                {
                    "source": station,
                    "target": station,
                    "source_type": left,
                    "target_type": right,
                    "time_min": 3,
                    "cost_min": 3.0,
                    "type": "coupling",
                    "weight": 1.0,
                }
            )
    net.add_edges(edges)
    return net


def bridge_graph() -> nx.Graph:
    """Two triangles joined through a degree-two intermediary."""
    graph = nx.Graph()
    graph.add_edges_from(
        [
            ("a", "b"),
            ("b", "c"),
            ("a", "c"),
            ("c", "x"),
            ("x", "d"),
            ("d", "e"),
            ("e", "f"),
            ("d", "f"),
        ]
    )
    return graph


def disconnected_paths() -> multi_layer_network:
    """Repeated within-layer prominence without any possible layer transfer."""
    net = multi_layer_network(directed=False, verbose=False)
    net.add_edges(
        [
            {
                "source": a,
                "target": b,
                "source_type": layer,
                "target_type": layer,
                "cost_min": 1.0,
            }
            for layer in ("one", "two")
            for a, b in (("a", "x"), ("x", "b"))
        ]
    )
    return net


def redundant_network() -> multi_layer_network:
    """Three identical path layers with uniform, complete identity coupling."""
    net = multi_layer_network(directed=False, verbose=False)
    net.add_edges(
        [
            {"source": a, "target": b, "source_type": layer, "target_type": layer}
            for layer in LAYERS
            for a, b in zip(STATIONS, STATIONS[1:])
        ]
        + [
            {
                "source": p,
                "target": p,
                "source_type": a,
                "target_type": b,
                "type": "coupling",
            }
            for p in STATIONS
            for a, b in itertools.combinations(LAYERS, 2)
        ]
    )
    return net


def layer_graph(net: multi_layer_network, layer: str) -> nx.Graph:
    """Induce exactly one layer, retaining its isolated replicas."""
    return nx.Graph(
        net.core_network.subgraph(n for n in net.core_network if n[1] == layer)
    )


def ranked(scores: Dict[Any, float]) -> List[Any]:
    """Descending score; lexicographic string ID breaks ties."""
    return sorted(scores, key=lambda node: (-scores[node], str(node)))


def entity_scores(
    replica_scores: Dict[Tuple[str, str], float],
    entities: Iterable[str],
    layers: Iterable[str],
) -> Dict[str, float]:
    """Sum replica scores, assigning zero to absent replicas."""
    return {
        entity: sum(replica_scores.get((entity, layer), 0.0) for layer in layers)
        for entity in entities
    }


def repeated_selection(
    net: multi_layer_network, metric: str = "betweenness", top_k: int = 2
) -> Dict[str, Any]:
    """Independently compute each layer, select, then aggregate all scores."""
    graph = net.core_network
    layers = sorted({node[1] for node in graph})
    entities = sorted({node[0] for node in graph})
    scores = {}
    counts = dict.fromkeys(entities, 0)
    for layer in layers:
        g = (
            graph.subgraph(node for node in graph if node[1] == layer)
            if metric == "pagerank"
            else layer_graph(net, layer)
        )
        values = (
            nx.pagerank(g, weight="confidence", tol=1e-12, max_iter=1000)
            if metric == "pagerank"
            else nx.betweenness_centrality(g, normalized=True, weight=None)
        )
        scores.update(values)
        for replica in ranked(values)[:top_k]:
            counts[replica[0]] += 1
    totals = entity_scores(scores, entities, layers)
    eligible = {entity: totals[entity] for entity in entities if counts[entity] >= 2}
    return {"scores": totals, "counts": counts, "ranking": ranked(eligible)}


def cross_layer_brokerage(g: nx.Graph) -> Dict[Any, float]:
    """Fraction of cross-layer endpoint shortest paths through each replica.

    Unordered endpoints have distinct physical IDs and distinct layers.
    All simple shortest paths have equal probability. Costs are cost_min.
    Endpoints are excluded. Denominator is all admissible pairs, including
    disconnected pairs (zero contribution). Intended only for tiny fixtures.
    """
    pairs = [
        (a, b) for a, b in itertools.combinations(g, 2) if a[0] != b[0] and a[1] != b[1]
    ]
    scores = dict.fromkeys(g, 0.0)
    for source, target in pairs:
        if not nx.has_path(g, source, target):
            continue
        paths = list(nx.all_shortest_paths(g, source, target, weight="cost_min"))
        for path in paths:
            for node in path[1:-1]:
                scores[node] += 1 / (len(paths) * len(pairs))
    return scores


def social_network() -> multi_layer_network:
    """Constructed relations, not sampled people or measured influence."""
    net = multi_layer_network(directed=False, verbose=False)
    routes = {
        "friendship": [("A", "B"), ("B", "C"), ("C", "D"), ("D", "E")],
        "collaboration": [("A", "C"), ("B", "C"), ("C", "D"), ("D", "E")],
        "mentorship": [("A", "D"), ("B", "D"), ("C", "D"), ("D", "E")],
    }
    net.add_nodes(
        [{"source": person, "type": layer} for layer in routes for person in STATIONS]
    )
    net.add_edges(
        [
            {
                "source": a,
                "target": b,
                "source_type": layer,
                "target_type": layer,
                "weight": 1.0,
                "cost_min": 1.0,
                "type": "relation",
            }
            for layer, pairs in routes.items()
            for a, b in pairs
        ]
        + [
            {
                "source": person,
                "target": person,
                "source_type": left,
                "target_type": right,
                "weight": 1.0,
                "cost_min": 1.0,
                "type": "coupling",
            }
            for person in STATIONS
            for left, right in itertools.combinations(routes, 2)
        ]
    )
    return net


def bootstrap_network(
    net: multi_layer_network, rng: np.random.Generator
) -> multi_layer_network:
    """Resample route observations within each layer, collapsing duplicate draws."""
    graph = net.core_network
    layers = sorted({node[1] for node in graph})
    replicate = multi_layer_network(directed=False, verbose=False)
    replicate.core_network = graph.copy()
    for layer in layers:
        edges = [
            (a, b, k, d)
            for a, b, k, d in graph.edges(keys=True, data=True)
            if a[1] == b[1] == layer
        ]
        replicate.core_network.remove_edges_from((a, b, k) for a, b, k, _ in edges)
        if not edges:
            continue
        draws = rng.integers(len(edges), size=len(edges))
        for i in draws:
            a, b, _, data = edges[i]
            if not replicate.core_network.has_edge(a, b):
                replicate.core_network.add_edge(a, b, **data)
    return replicate


def social_uncertainty(net: multi_layer_network, samples: int = 100) -> Dict[str, Any]:
    """Within-layer edge bootstrap; keep replicas and identity coupling fixed."""
    rng = np.random.default_rng(SEED)
    graph = net.core_network
    entities = sorted({node[0] for node in graph})
    ranks = {entity: [] for entity in entities}
    selected = dict.fromkeys(entities, 0)
    paired = []
    for _ in range(samples):
        replicate = bootstrap_network(net, rng)
        result = repeated_selection(replicate)
        order = ranked(result["scores"])
        for entity in entities:
            ranks[entity].append(order.index(entity) + 1)
            selected[entity] += entity in result["ranking"][:3]
        paired.append(result["scores"]["D"] - result["scores"]["C"])
    return {
        "ranks": ranks,
        "membership": {entity: count / samples for entity, count in selected.items()},
        "paired_D_minus_C": paired,
        "samples": samples,
    }


def biology_network() -> multi_layer_network:
    """Construct a toy gene-labelled network, with no biological ground truth."""
    net = social_network()
    mapping = {
        (entity, layer): (
            "G" + entity,
            {
                "friendship": "ppi",
                "collaboration": "regulation",
                "mentorship": "coexpression",
            }[layer],
        )
        for entity, layer in net.core_network
    }
    net.core_network = nx.relabel_nodes(net.core_network, mapping)
    for i, (_, _, _, data) in enumerate(net.core_network.edges(keys=True, data=True)):
        data["confidence"] = (i % 4 + 1) / 4
    return net


def degree_null_network(
    net: multi_layer_network, rng: np.random.Generator
) -> multi_layer_network:
    """Pair within-layer stubs; preserve replicas, degree and confidence multiset."""
    replicate = multi_layer_network(directed=False, verbose=False)
    replicate.core_network = net.core_network.copy()
    for layer in sorted({n[1] for n in net.core_network}):
        g = layer_graph(net, layer)
        nodes = list(g)
        null = nx.configuration_model(
            [g.degree(node) for node in nodes], seed=int(rng.integers(2**31))
        )
        weights = sorted(data["confidence"] for _, _, data in g.edges(data=True))
        rng.shuffle(weights)
        replicate.core_network.remove_edges_from(
            [
                (a, b, k)
                for a, b, k in list(replicate.core_network.edges(keys=True))
                if a[1] == b[1] == layer
            ]
        )
        for (a, b, key), confidence in zip(null.edges(keys=True), weights):
            replicate.core_network.add_edge(
                nodes[a], nodes[b], key=key, confidence=confidence
            )
    return replicate


def biology_audit(net: multi_layer_network, samples: int = 100) -> Dict[str, Any]:
    """Degree-preserving layer null; fixed observability and confidence multiset."""
    rng = np.random.default_rng(SEED)
    weighted = repeated_selection(net, metric="pagerank")
    unweighted_net = multi_layer_network(directed=False, verbose=False)
    unweighted_net.core_network = net.core_network.copy()
    for _, _, data in unweighted_net.core_network.edges(data=True):
        data["confidence"] = 1.0
    unweighted = repeated_selection(unweighted_net, metric="pagerank")
    counts = dict.fromkeys(weighted["counts"], 0)
    for _ in range(samples):
        replicate = degree_null_network(net, rng)
        selected = repeated_selection(replicate, metric="pagerank")
        for entity in counts:
            counts[entity] += entity in selected["ranking"]
    return {
        "weighted": weighted,
        "unweighted": unweighted,
        "null_frequency": {entity: count / samples for entity, count in counts.items()},
    }


def disrupted_network(net: multi_layer_network) -> multi_layer_network:
    """Reduce metro capacity 40%; fixed throughput-delay proxy cost = time/0.6."""
    result = multi_layer_network(directed=False, verbose=False)
    result.core_network = net.core_network.copy()
    for a, b, data in result.core_network.edges(data=True):
        if a[1] == b[1] == "metro":
            data["capacity_per_hour"] *= 0.6
            data["cost_min"] = data["time_min"] / 0.6
    return result


def accessibility(net: multi_layer_network, threshold: float = 20) -> Dict[str, float]:
    """Best replica-to-replica cost per unordered station pair, budget minutes."""
    g = nx.Graph(net.core_network)
    distances = dict(nx.all_pairs_dijkstra_path_length(g, weight="cost_min"))
    costs = [
        min(
            distances[(a, left)].get((b, right), math.inf)
            for left in LAYERS
            for right in LAYERS
        )
        for a, b in itertools.combinations(STATIONS, 2)
    ]
    return {
        "within_20_min": sum(cost <= threshold for cost in costs) / len(costs),
        "mean_cost_min": float(np.mean(costs)),
    }


def coverage_example() -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Exercise actual DSL coverage, including a missing replica and tied score."""
    rows = [
        {"person": p, "layer": layer, "score": score}
        for layer, values in {
            "one": [("A", 3), ("B", 2), ("C", 2)],
            "two": [("A", 3), ("B", 2), ("C", 1)],
            "three": [("A", 3), ("C", 2)],
        }.items()
        for p, score in values
    ]
    net = multi_layer_network(directed=False, verbose=False)
    net.add_nodes(
        [
            {"source": row["person"], "type": row["layer"], "score": row["score"]}
            for row in rows
        ]
    )

    def book_score(g: nx.Graph, nodes: Optional[List[Any]] = None) -> Dict[Any, float]:
        return {
            node: g.nodes[node]["score"] for node in (g if nodes is None else nodes)
        }

    outputs = {}
    missing = object()
    # The registry has no unregister API; restore only this temporary name.
    previous = {
        field: getattr(measure_registry, field).get("book_score", missing)
        for field in ("_measures", "_targets")
    }
    try:
        measure_registry.register("book_score")(book_score)
        for mode, kwargs in [
            ("any", {}),
            ("all", {}),
            ("at_least", {"k": 2}),
            ("fraction", {"p": 2 / 3}),
        ]:
            result = (
                Q.nodes()
                .compute("book_score")
                .per_layer()
                .top_k(2, "book_score")
                .end_grouping()
                .coverage(mode=mode, **kwargs)
                .execute(net, progress=False)
            )
            outputs[mode] = result.items
    finally:
        for field, value in previous.items():
            mapping = getattr(measure_registry, field)
            if value is missing:
                mapping.pop("book_score", None)
            else:
                mapping["book_score"] = value
    return rows, outputs


def scope_demo(net: multi_layer_network) -> Dict[str, Any]:
    """Compare real DSL output with independently specified NetworkX graphs."""
    full = Q.nodes().compute("betweenness_centrality").execute(net, progress=False)
    restricted = (
        Q.nodes()
        .from_layers(L["metro"])
        .compute("betweenness_centrality")
        .execute(net, progress=False)
    )
    grouped = (
        Q.nodes()
        .compute("betweenness_centrality")
        .per_layer()
        .execute(net, progress=False)
    )
    filtered = (
        Q.nodes()
        .where(layer="metro")
        .compute("betweenness_centrality")
        .execute(net, progress=False)
    )
    metric = "betweenness_centrality"
    expected = nx.betweenness_centrality(nx.Graph(net.core_network), weight=None)
    assert full.attributes[metric] == expected
    assert grouped.attributes[metric] == expected
    assert all(filtered.attributes[metric][n] == expected[n] for n in filtered.items)
    assert restricted.attributes[metric] == nx.betweenness_centrality(
        layer_graph(net, "metro"), weight=None
    )
    return {
        "full": full,
        "restricted": restricted,
        "grouped": grouped,
        "filtered": filtered,
    }


def measured_betweenness(
    g: nx.Graph, samples: int = None
) -> Tuple[Dict[Any, float], float, int]:
    """Measure Python allocations (not RSS) and wall time for one seeded call."""
    tracemalloc.start()
    start = time.perf_counter()
    values = nx.betweenness_centrality(g, k=samples, seed=SEED, normalized=True)
    elapsed = time.perf_counter() - start
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return values, elapsed, peak


def write_table(
    output: Path, name: str, columns: List[str], rows: Iterable[Iterable[Any]]
) -> None:
    """Write one data source as CSV and a narrow, build-included RST table."""
    rows = list(rows)
    with (output / (name + ".csv")).open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(columns)
        writer.writerows(rows)
    lines = [".. list-table::", "   :header-rows: 1", ""]
    for row in [columns] + rows:
        for i, value in enumerate(row):
            if isinstance(value, float):
                value = f"{value:.4g}"
            lines.append(f"   {'* -' if i == 0 else '  -'} {value}")
    (output / (name + ".txt")).write_text("\n".join(lines) + "\n", encoding="utf-8")


def figures(net: multi_layer_network, output: Path) -> None:
    """Fixed replica grid, physical projection, and two identical-topology layouts."""
    g = nx.Graph(net.core_network)
    flat = net.flatten_to_monoplex(method="first")
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.5))
    positions = {
        (station, layer): (i, j)
        for j, layer in enumerate(LAYERS)
        for i, station in enumerate(STATIONS)
    }
    colors = ["#0072B2", "#D55E00", "#009E73"]
    for j, layer in enumerate(LAYERS):
        nodes = [n for n in g if n[1] == layer]
        nx.draw_networkx_nodes(
            g,
            positions,
            nodelist=nodes,
            node_color=colors[j],
            node_size=190,
            ax=axes[0],
        )
        axes[0].text(-0.7, j, layer, fontsize=9)
    for a, b in g.edges:
        interlayer = a[1] != b[1]
        distance = sum(abs(x - y) for x, y in zip(positions[a], positions[b]))
        # Curve nonadjacent edges so intermediate replicas are not false junctions.
        bend = (0.18 if interlayer else 0.25) if distance > 1 else 0
        axes[0].add_patch(
            FancyArrowPatch(
                positions[a],
                positions[b],
                arrowstyle="-",
                connectionstyle=f"arc3,rad={bend}",
                shrinkA=7,
                shrinkB=7,
                linewidth=1,
                linestyle="dashed" if interlayer else "solid",
                alpha=0.35 if interlayer else 1,
                color="#333333",
            )
        )
    nx.draw_networkx_labels(
        g, positions, labels={n: n[0] for n in g}, font_size=8, ax=axes[0]
    )
    nx.draw_networkx(
        flat, nx.circular_layout(flat), ax=axes[1], node_size=350, node_color="#dddddd"
    )
    axes[0].set_title("Replicas; dashed identity transfers")
    axes[1].set_title("Physical projection; transfers lost")
    for ax in axes:
        ax.axis("off")
    fig.tight_layout()
    fig.savefig(output / "representations.png", dpi=180)
    plt.close(fig)
    fig, axes = plt.subplots(1, 2, figsize=(8, 3.5))
    for ax, seed in zip(axes, (7, 42)):
        pos = nx.spring_layout(flat, seed=seed, weight=None)
        nx.draw_networkx(flat, pos, ax=ax, node_color="#dddddd", node_size=350)
        ax.annotate(
            "C: same neighbors",
            xy=pos["C"],
            xytext=(0.02, 0.98),
            textcoords="axes fraction",
            arrowprops={"arrowstyle": "->"},
            fontsize=9,
        )
        ax.set_title(f"Same edges, layout seed {seed}")
        ax.axis("off")
    fig.tight_layout()
    fig.savefig(output / "layouts.png", dpi=180)
    plt.close(fig)


def generate(output: Path) -> Dict[str, Any]:
    """Regenerate every claim-bearing artifact and full SHA-256 manifest."""
    output.mkdir(parents=True, exist_ok=True)
    net = commuter_network()
    graph = nx.Graph(net.core_network)
    write_table(
        output,
        "commuter_edges",
        ["From", "To", "Mode", "Minutes"],
        [
            (a[0], b[0], a[1], d["time_min"])
            for a, b, d in graph.edges(data=True)
            if a[1] == b[1]
        ],
    )
    (output / "commuter.json").write_text(
        json.dumps(
            nx.node_link_data(net.core_network, edges="edges"), sort_keys=True, indent=2
        )
        + "\n",
        encoding="utf-8",
    )
    bridge = bridge_graph()
    values = nx.betweenness_centrality(bridge, normalized=False)
    write_table(
        output,
        "micro",
        ["Node", "Degree", "Raw betweenness"],
        [(n, bridge.degree(n), values[n]) for n in sorted(bridge)],
    )
    replicated = nx.Graph()
    for layer in ("one", "two"):
        replicated.add_edges_from(((a, layer), (b, layer)) for a, b in bridge.edges)
    replicated.add_edges_from(((n, "one"), (n, "two")) for n in bridge)
    replica_between = nx.betweenness_centrality(replicated, normalized=False)
    write_table(
        output,
        "micro_replicas",
        ["Replica", "Degree", "Raw B"],
        [
            (f"{n}/one", replicated.degree((n, "one")), replica_between[(n, "one")])
            for n in ("c", "x", "d")
        ],
    )
    counterexample = disconnected_paths()
    local = repeated_selection(counterexample, top_k=1)
    cross = cross_layer_brokerage(nx.Graph(counterexample.core_network))
    write_table(
        output,
        "counterexample",
        ["Person", "Top-one hits", "Cross-layer B"],
        [
            (p, local["counts"][p], sum(v for n, v in cross.items() if n[0] == p))
            for p in sorted(local["counts"])
        ],
    )
    scopes = scope_demo(net)
    write_table(
        output,
        "scope",
        ["Replica", "Full", "Metro induced"],
        [
            (
                n[0],
                scopes["full"].attributes["betweenness_centrality"][n],
                scopes["restricted"].attributes["betweenness_centrality"][n],
            )
            for n in scopes["restricted"].items
        ],
    )
    coupling_degree = [
        (s, graph.degree((s, "metro")), layer_graph(net, "metro").degree((s, "metro")))
        for s in STATIONS
    ]
    write_table(
        output,
        "coupling_degree",
        ["Station", "Supra degree", "Metro degree"],
        coupling_degree,
    )
    rows, coverage = coverage_example()
    write_table(
        output,
        "coverage_input",
        ["Person", "Layer", "Score"],
        [(r["person"], r["layer"], r["score"]) for r in rows],
    )
    write_table(
        output,
        "coverage",
        ["Mode", "Selected replicas"],
        [
            (mode, ", ".join(f"{p}/{layer}" for p, layer in replicas))
            for mode, replicas in coverage.items()
        ],
    )
    totals = entity_scores(
        {(r["person"], r["layer"]): r["score"] for r in rows},
        ("A", "B", "C"),
        ("one", "two", "three"),
    )
    write_table(
        output,
        "entity_order",
        ["Rank", "Person", "Sum (missing = 0)"],
        [(i + 1, p, totals[p]) for i, p in enumerate(ranked(totals))],
    )
    social = social_network()
    flat = social.flatten_to_monoplex(method="first")
    supra = nx.Graph(social.core_network)
    degree = entity_scores(
        dict(supra.degree()), STATIONS, ("friendship", "collaboration", "mentorship")
    )
    between = entity_scores(
        nx.betweenness_centrality(supra),
        STATIONS,
        ("friendship", "collaboration", "mentorship"),
    )
    flat_degree = dict(flat.degree())
    flat_between = nx.betweenness_centrality(flat)
    write_table(
        output,
        "social_control",
        ["Person", "Flat deg.", "Sum deg.", "Flat B", "Sum B"],
        [(p, flat_degree[p], degree[p], flat_between[p], between[p]) for p in STATIONS],
    )
    selection = repeated_selection(social)
    write_table(
        output,
        "social_selection",
        ["Person", "Layer hits", "Sum layer B", "Eligible"],
        [
            (
                p,
                selection["counts"][p],
                selection["scores"][p],
                p in selection["ranking"],
            )
            for p in ranked(selection["scores"])
        ],
    )
    uq = social_uncertainty(social)
    write_table(
        output,
        "social_uq",
        ["Person", "Rank median", "Rank 5%-95%", "Top-3 frequency"],
        [
            (
                p,
                float(np.median(uq["ranks"][p])),
                f"{np.quantile(uq['ranks'][p], .05):.0f}-{np.quantile(uq['ranks'][p], .95):.0f}",
                uq["membership"][p],
            )
            for p in STATIONS
        ],
    )
    (output / "social_replicates.json").write_text(
        json.dumps(uq, sort_keys=True, indent=2) + "\n", encoding="utf-8"
    )
    commuter_uq = social_uncertainty(net)
    write_table(
        output,
        "commuter_uq",
        ["Station", "Rank median", "Final top-3 frequency"],
        [
            (p, float(np.median(commuter_uq["ranks"][p])), commuter_uq["membership"][p])
            for p in STATIONS
        ],
    )
    (output / "commuter_replicates.json").write_text(
        json.dumps(commuter_uq, sort_keys=True, indent=2) + "\n", encoding="utf-8"
    )
    write_table(
        output,
        "paired",
        ["Contrast", "Mean", "5%", "95%", "Pr(>0)"],
        [
            (
                "D minus C",
                float(np.mean(uq["paired_D_minus_C"])),
                float(np.quantile(uq["paired_D_minus_C"], 0.05)),
                float(np.quantile(uq["paired_D_minus_C"], 0.95)),
                float(np.mean(np.asarray(uq["paired_D_minus_C"]) > 0)),
            )
        ],
    )
    audit = biology_audit(biology_network())
    write_table(
        output,
        "biology",
        ["Gene label", "Unweighted hits", "Weighted hits", "Null retention"],
        [
            (
                p,
                audit["unweighted"]["counts"][p],
                audit["weighted"]["counts"][p],
                audit["null_frequency"][p],
            )
            for p in audit["weighted"]["counts"]
        ],
    )
    disrupted = disrupted_network(net)
    write_table(
        output,
        "transport",
        ["Scenario", "Mean min.", "Within 20 min."],
        [
            (name, accessibility(n)["mean_cost_min"], accessibility(n)["within_20_min"])
            for name, n in [("Baseline", net), ("Metro capacity x 0.6", disrupted)]
        ],
    )
    baseline_b = entity_scores(cross_layer_brokerage(graph), STATIONS, LAYERS)
    changed_b = entity_scores(
        cross_layer_brokerage(nx.Graph(disrupted.core_network)), STATIONS, LAYERS
    )
    write_table(
        output,
        "transport_brokerage",
        ["Station", "Before", "After"],
        [(p, baseline_b[p], changed_b[p]) for p in STATIONS],
    )
    query = Q.nodes().compute("degree", "degree").where(layer="metro").limit(5)
    result = query.execute(net, progress=False, explain_plan=True)
    baseline = query.execute(net, progress=False, optimize=False)
    assert result.items == baseline.items and result.attributes == baseline.attributes
    plan = result.explain_plan()
    plan_text = (
        "\n".join(
            [
                "Original logical plan:",
                plan["original_logical_plan"],
                "Rewritten logical plan:",
                plan["optimized_logical_plan"],
                "Applied rules: " + ", ".join(plan["rule_ids_applied"]),
                "Result equivalence (items and attributes): PASS",
            ]
        )
        .replace("└──", "\\--")
        .replace("├──", "+--")
        .replace("│", "|")
    )
    plan_text = "\n".join(
        textwrap.fill(line, width=72, subsequent_indent="        ")
        for line in plan_text.splitlines()
    )
    (output / "plan.txt").write_text(plan_text + "\n", encoding="utf-8")
    (output / "plan.json").write_text(
        json.dumps(plan, indent=2) + "\n", encoding="utf-8"
    )
    workload = nx.barabasi_albert_graph(250, 3, seed=SEED)
    exact, t_exact, m_exact = measured_betweenness(workload)
    approximate, t_approx, m_approx = measured_betweenness(workload, samples=32)
    exact_top = set(ranked(exact)[:10])
    approx_top = set(ranked(approximate)[:10])
    write_table(
        output,
        "performance",
        ["Method", "Seconds", "Python peak KiB", "Top-10 overlap"],
        [
            ("Exact", t_exact, m_exact / 1024, 1.0),
            ("32 sources", t_approx, m_approx / 1024, len(exact_top & approx_top) / 10),
        ],
    )
    redundant = redundant_network()
    projection = redundant.flatten_to_monoplex(method="first")
    replica_degree = entity_scores(
        dict(redundant.core_network.degree()), STATIONS, LAYERS
    )
    mean_degree = {
        p: sum(layer_graph(redundant, layer).degree((p, layer)) for layer in LAYERS) / 3
        for p in STATIONS
    }
    assert (
        ranked(dict(projection.degree()))
        == ranked(mean_degree)
        == ranked(replica_degree)
    )
    write_table(
        output,
        "negative_control",
        ["Entity", "Flat degree", "Sum replica degree", "Mean route degree"],
        [
            (p, projection.degree(p), replica_degree[p], mean_degree[p])
            for p in STATIONS
        ],
    )
    figures(net, output)
    cpu_details = json.loads(
        subprocess.check_output(
            ["lscpu", "--json"], text=True, env={**os.environ, "LC_ALL": "C"}
        )
    )["lscpu"]
    cpu_model = next(
        (row["data"] for row in cpu_details if row["field"] == "Model name:"),
        platform.processor(),
    )
    (output / "performance_environment.txt").write_text(
        textwrap.fill(
            f"Measured on {cpu_model}; {platform.system()} {platform.machine()}, "
            f"{os.cpu_count()} logical CPUs, Python {platform.python_version()}, "
            f"NetworkX {nx.__version__}. The workload has {len(workload)} nodes "
            f"and {workload.number_of_edges()} edges. These are single-run "
            "measurements on the build host, not portable speed guarantees.",
            width=85,
        )
        + "\n",
        encoding="utf-8",
    )
    files = {
        str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in [
            Path(__file__),
            ROOT / "book/requirements.lock",
            ROOT / "book/requirements.in",
            ROOT / "book/conf.py",
        ]
    }
    files.update(
        {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(output.iterdir())
            if p.name != "manifest.json"
        }
    )
    manifest = {
        "status": "constructed synthetic examples; no empirical population inference",
        "source_commit": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip(),
        "source_dirty": bool(
            subprocess.check_output(
                ["git", "status", "--porcelain"], cwd=ROOT, text=True
            ).strip()
        ),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "processor": platform.processor(),
        "cpu_model": cpu_model,
        "logical_cpus": os.cpu_count(),
        "seed": SEED,
        "py3plex_version": importlib.metadata.version("py3plex"),
        "packages": {
            name: importlib.metadata.version(name)
            for name in (
                "py3plex",
                "networkx",
                "numpy",
                "scipy",
                "matplotlib",
                "sphinx",
            )
        },
        "benchmark": {
            "nodes": len(workload),
            "edges": workload.number_of_edges(),
            "sources": 32,
            "repetitions": 1,
            "memory": "tracemalloc, not RSS",
            "max_abs_error": max(abs(exact[n] - approximate[n]) for n in exact),
        },
        "sha256": files,
    }
    (output / "manifest.json").write_text(
        json.dumps(manifest, sort_keys=True, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


def main() -> None:
    """Command-line companion build."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "book/_build/evidence")
    args = parser.parse_args()
    with suppress_warnings("degree_ambiguity", "node_replica_confusion"):
        manifest = generate(args.output)
    print(f"Generated book evidence at {args.output}")
    print(f"Source: {manifest['source_commit']} (dirty={manifest['source_dirty']})")


if __name__ == "__main__":
    main()
