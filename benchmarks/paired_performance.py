"""Paired HEAD-revision benchmarks with exact result digests.

Run from the worktree: python benchmarks/paired_performance.py --repeats 3
The baseline is extracted under feedback/, never from a dirty checkout.
Each pair uses fresh processes, identical seeds and single-threaded BLAS.
Timing excludes setup, warmup, process startup and parity serialization.
"""

import argparse
import gc
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import shutil
import statistics
import struct
import subprocess
import sys
import tarfile
import time
import tracemalloc
import warnings


BASE = "dc3791d4"


def canonical(value):
    """Preserve float bits, mapping/item order, array dtype and storage."""
    import numpy as np
    import scipy.sparse as sp
    from py3plex.dsl.result import QueryResult
    from py3plex.core.multinet import multi_layer_network

    if isinstance(value, multi_layer_network):
        value = value.core_network
    if hasattr(value, "is_multigraph"):
        return canonical((
            type(value).__name__, value.graph, list(value.nodes(data=True)),
            [(node, list(neighbors)) for node, neighbors in value.adj.items()],
            list(value.edges(keys=True, data=True)) if value.is_multigraph()
            else list(value.edges(data=True)),
            [(node, list(value.pred[node])) for node in value]
            if value.is_directed() else None,
        ))
    if isinstance(value, QueryResult):
        provenance = value.meta.get("provenance", {})
        return canonical((
            value.target, value.items, value.attributes,
            sorted(value.computed_metrics), value.meta.get("grouping"),
            provenance.get("network_fingerprint"), provenance.get("query"),
            provenance.get("randomness"),
        ))
    if sp.issparse(value):
        return canonical((value.shape, value.data, value.indices, value.indptr))
    if isinstance(value, np.ndarray):
        return ("array", value.dtype.str, value.shape, value.tobytes().hex())
    if isinstance(value, np.generic):
        return canonical(value.item())
    if isinstance(value, float):
        return ("float", struct.pack("!d", value).hex())
    if isinstance(value, dict):
        return ("dict", [(canonical(key), canonical(item)) for key, item in value.items()])
    if isinstance(value, (tuple, list)):
        return (type(value).__name__, [canonical(item) for item in value])
    return value


def digest(value):
    return hashlib.sha256(json.dumps(canonical(value), separators=(",", ":")).encode()).hexdigest()


def fixture(replicas):
    from py3plex.core.multinet import multi_layer_network

    per_layer = replicas // 4
    net = multi_layer_network(directed=False, verbose=False)
    nodes = [{"source": str(node), "type": str(layer)}
             for layer in range(4) for node in range(per_layer)]
    rows = [{"source": str(node), "target": str((node + step) % per_layer),
             "source_type": str(layer), "target_type": str(layer),
             "weight": 0.1 * step}
            for layer in range(4) for node in range(per_layer)
            for step in [1, 2, 3]]
    net.add_nodes(nodes)
    net.add_edges(rows)
    return net, nodes, rows


def worker():
    import networkx as nx
    import numpy as np
    import scipy
    from py3plex.core.multinet import multi_layer_network
    from py3plex.core.parsers import _parse_csv_edgelist
    from py3plex.dsl import Q
    from py3plex.dsl.program import clear_global_cache
    from py3plex.algorithms.community_detection.multilayer_modularity import (
        louvain_multilayer, multilayer_modularity,
    )
    from py3plex.uncertainty.bootstrap import bootstrap_metric
    from py3plex.uncertainty.resampling_graph import bootstrap_network_edges

    warnings.filterwarnings("ignore")
    net, nodes, rows = fixture(4096)
    small, _, _ = fixture(512)
    tiny, _, _ = fixture(64)
    net.get_supra_adjacency_matrix()
    partition = {replica: int(replica[0]) % 8 for replica in net.get_nodes()}
    result = Q.nodes().compute("degree").execute(net, progress=False)
    program = Q.nodes().compute("degree").where(layer="0").order_by("degree").compile()
    csv_path = Path.cwd() / "feedback" / "paired-input.csv"
    csv_path.parent.mkdir(exist_ok=True)
    with csv_path.open("w", encoding="utf-8") as stream:
        stream.write("source,target,source_layer,target_layer,weight\n")
        for row in rows:
            stream.write(",".join(str(row[key]) for key in [
                "source", "target", "source_type", "target_type", "weight"
            ]) + "\n")

    def bulk():
        graph = multi_layer_network(directed=False, verbose=False)
        graph.add_nodes(nodes)
        graph.add_edges(rows)
        return graph

    def cache(policy):
        return program.execute(net, seed=42, progress=False, cache_policy=policy)

    def louvain():
        assignment = louvain_multilayer(tiny, random_state=42, max_iter=1)
        return assignment, np.random.get_state()

    def community_cases():
        cases = []
        for directed in [False, True]:
            graph = multi_layer_network(directed=directed, verbose=False)
            graph.add_nodes([{"source": str(i), "type": layer}
                             for i in range(6) for layer in ["L", "M"]])
            graph.add_edges([
                [str(i), layer, str(j), layer, value]
                for layer in ["L", "M"]
                for i, j, value in [(0, 0, 0.1), (0, 1, 0.2), (0, 1, 0.3),
                                    (2, 1, 0.7), (3, 2, 1e-9), (4, 0, 0.0)]
            ], input_type="list")
            for seed in range(10):
                gamma = {"L": 0.7, "M": 1.3}
                omega = np.array([[0.0, 0.1], [0.7, 0.0]])
                assignment = louvain_multilayer(
                    graph, gamma=gamma, omega=omega, random_state=seed, max_iter=5
                )
                cases.append((assignment, multilayer_modularity(
                    graph, assignment, gamma, omega), np.random.get_state()))
        return cases

    def gain_diagnostic():
        # Reproduce HEAD's arithmetic for one local move, separately from
        # subtracting two public objective scores. These are not interchangeable
        # bit oracles, even when they represent the same mathematical gain.
        replicas = list(tiny.get_nodes())
        layers = list(tiny.layers)
        labels = [layers.index(layer) for _, layer in replicas]
        matrix = tiny.get_supra_adjacency_matrix().tocoo()
        degree = np.zeros(len(replicas))
        mass = np.zeros(len(layers))
        observed = 0.0
        for u, v, value in zip(matrix.row, matrix.col, matrix.data):
            if labels[u] == labels[v]:
                degree[u] += value
                mass[labels[u]] += value
                if (u, v) in [(0, 1), (1, 0)]:
                    observed += value
        total = mass.sum()
        by_node = {}
        for u, (node, _) in enumerate(replicas):
            by_node.setdefault(node, []).append(u)
        for indices in by_node.values():
            for u in indices:
                for v in indices:
                    if u != v:
                        total += 1.0
        penalty = 2 * degree[0] / mass[labels[0]]
        local = (observed - penalty * (degree[1] - degree[0] + degree[0])) / total
        before = dict(zip(replicas, range(len(replicas))))
        after = dict(before)
        after[replicas[0]] = before[replicas[1]]
        brute = multilayer_modularity(tiny, after) - multilayer_modularity(tiny, before)
        return {"local_gain_hex": float(local).hex(), "rescored_gain_hex": brute.hex(),
                "exactly_equal": float(local).hex() == brute.hex()}

    workloads = {
        "cache_auto_degree": lambda: cache("auto"),
        "cache_disabled_degree": lambda: cache("disabled"),
        "complete_export": lambda: result.to_networkx(net),
        "bootstrap8_degree": lambda: Q.nodes().compute("degree").uq(
            method="bootstrap", n_samples=8, seed=42
        ).execute(small, progress=False),
        "bootstrap8_generic": lambda: bootstrap_metric(
            small, lambda graph: dict(graph.core_network.degree()),
            n_boot=8, random_state=42, n_jobs=1,
        ),
        "resample_edges": lambda: bootstrap_network_edges(small, seed=42),
        "betweenness32": lambda: Q.nodes().compute(
            "betweenness_centrality", approx=True, n_samples=32, seed=42
        ).execute(small, progress=False),
        "louvain64_one_sweep": louvain,
        "community_parity_20_cases": community_cases,
        "modularity4096": lambda: multilayer_modularity(net, partition),
        "degree4096": lambda: Q.nodes().compute("degree").execute(net, progress=False),
        "degree4096_no_optimizer": lambda: Q.nodes().compute("degree").execute(
            net, progress=False, optimize=False),
        "csv4096": lambda: _parse_csv_edgelist(str(csv_path), False, True)[0],
        "bulk4096": bulk,
    }
    report = {}
    try:
        # Measure admission against disabled execution in alternating order,
        # not at different points in a process's CPU-frequency warmup.
        clear_global_cache()
        gc.collect()
        cache("auto")
        cache("disabled")
        cache_samples = {"auto": [], "disabled": []}
        cache_values = {}
        gc.disable()
        try:
            for repeat in range(5):
                policies = ["auto", "disabled"] if repeat % 2 == 0 else ["disabled", "auto"]
                for policy in policies:
                    start = time.perf_counter_ns()
                    cache_values[policy] = cache(policy)
                    cache_samples[policy].append((time.perf_counter_ns() - start) / 1e6)
        finally:
            gc.enable()
        for policy, samples in cache_samples.items():
            report[f"cache_{policy}_degree"] = {
                "ms": statistics.median(samples), "samples_ms": samples,
                "digest": digest(cache_values[policy]),
            }
        for name, operation in workloads.items():
            if name.startswith("cache_"):
                continue
            clear_global_cache()
            gc.collect()
            operation()
            samples = []
            gc.disable()
            try:
                for _ in range(5):
                    start = time.perf_counter_ns()
                    value = operation()
                    samples.append((time.perf_counter_ns() - start) / 1e6)
            finally:
                gc.enable()
            report[name] = {"ms": statistics.median(samples), "samples_ms": samples,
                            "digest": digest(value)}
        tracemalloc.start()
        multilayer_modularity(net, partition)
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        report["modularity4096"]["peak_bytes"] = peak
        report["input_csr_digest"] = digest(net.get_supra_adjacency_matrix())
        report["local_vs_rescoring"] = gain_diagnostic()
        report["environment"] = {
            "python": platform.python_version(), "numpy": np.__version__,
            "scipy": scipy.__version__, "networkx": nx.__version__,
            "platform": platform.platform(), "replicas": 4096,
            "edges": len(rows), "hash_seed": os.environ.get("PYTHONHASHSEED"),
        }
        print(json.dumps(report))
    finally:
        csv_path.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", default=BASE)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--output", default="feedback/performance-results.json")
    args = parser.parse_args()
    if args.worker:
        worker()
        return
    if args.repeats < 1:
        parser.error("--repeats must be positive")
    root = Path(__file__).resolve().parents[1]
    baseline = root / "feedback" / "paired-baseline"
    if baseline.exists():
        raise RuntimeError(f"Refusing to overwrite {baseline}")
    baseline.mkdir(parents=True)
    revision = subprocess.check_output(
        ["git", "rev-parse", args.baseline], cwd=root, text=True
    ).strip()
    archive = subprocess.check_output(["git", "archive", revision, "py3plex"], cwd=root)
    with tarfile.open(fileobj=io.BytesIO(archive)) as bundle:
        bundle.extractall(baseline, filter="data")
    pairs = {"baseline": [], "candidate": []}
    try:
        for repeat in range(args.repeats):
            order = ["baseline", "candidate"] if repeat % 2 == 0 else ["candidate", "baseline"]
            for label in order:
                path = baseline if label == "baseline" else root
                env = dict(os.environ, PYTHONPATH=str(path), PYTHONHASHSEED="0",
                           OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1",
                           MKL_NUM_THREADS="1")
                output = subprocess.check_output(
                    [sys.executable, str(Path(__file__).resolve()), "--worker"],
                    cwd=path, env=env, text=True,
                )
                pairs[label].append(json.loads(output))
        summary = {"baseline_commit": revision, "repeats": args.repeats,
                   "environment": pairs["candidate"][0]["environment"], "workloads": {}}
        for name, first in pairs["candidate"][0].items():
            if not isinstance(first, dict) or "ms" not in first:
                continue
            old = [run[name]["ms"] for run in pairs["baseline"]]
            new = [run[name]["ms"] for run in pairs["candidate"]]
            digests = {run[name]["digest"] for runs in pairs.values() for run in runs}
            summary["workloads"][name] = {
                "baseline_ms": old, "candidate_ms": new,
                "baseline_median_ms": statistics.median(old),
                "candidate_median_ms": statistics.median(new),
                "speedup": statistics.median(old) / statistics.median(new),
                "exact_digest_parity": len(digests) == 1,
                "digest": first["digest"],
                "worker_samples_ms": {
                    label: [run[name]["samples_ms"] for run in runs]
                    for label, runs in pairs.items()
                },
            }
        summary["csr_parity"] = len({
            run["input_csr_digest"] for runs in pairs.values() for run in runs
        }) == 1
        summary["modularity_peak_bytes"] = {
            label: [run["modularity4096"]["peak_bytes"] for run in runs]
            for label, runs in pairs.items()
        }
        summary["local_vs_rescoring"] = {
            label: runs[0]["local_vs_rescoring"] for label, runs in pairs.items()
        }
        timings = {name: row["candidate_median_ms"]
                   for name, row in summary["workloads"].items()}
        summary["observed_acceptance"] = {
            "auto_cache_within_10_percent_of_disabled":
                timings["cache_auto_degree"] <= 1.1 * timings["cache_disabled_degree"],
            "complete_export_le_120_ms": timings["complete_export"] <= 120,
            "bootstrap8_degree_le_55_ms": timings["bootstrap8_degree"] <= 55,
            "bootstrap8_generic_le_55_ms": timings["bootstrap8_generic"] <= 55,
            "louvain64_sweep_le_100_ms": timings["louvain64_one_sweep"] <= 100,
            "modularity_le_25_ms_and_4_MiB":
                timings["modularity4096"] <= 25
                and max(summary["modularity_peak_bytes"]["candidate"]) <= 4 * 1024**2,
            "degree_le_30_ms": timings["degree4096"] <= 30,
            "csv_le_120_ms": timings["csv4096"] <= 120,
            "bulk_le_60_ms": timings["bulk4096"] <= 60,
        }
        destination = root / args.output
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(json.dumps(summary, indent=2) + "\n")
        print(json.dumps(summary, indent=2))
        if not summary["csr_parity"] or not all(
            row["exact_digest_parity"] for row in summary["workloads"].values()
        ):
            raise SystemExit("Exact parity failed")
    finally:
        shutil.rmtree(baseline)


if __name__ == "__main__":
    main()
