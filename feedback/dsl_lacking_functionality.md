# DSL gaps encountered in the MLKing2013 analyses

## Audit corrections

The initial summary used Python post-processing for distinct physical IDs,
layer-pair edge counts, and mean/max degree. Native DSL grouping, distinct,
and aggregation already cover these operations. Counting activity-file records
is a separate tabular-data task, not a network query.

Built-in `pagerank` was already weighted: NetworkX's default uses `"weight"`.
Sorting custom computed columns already worked. Neither was a missing feature.
The actual gaps were explicit PageRank parameters, custom operator parameters,
filtering computed values, independent layer community partitions, and convenient
cross-layer/result exports.

## Implemented APIs

`compute()` forwards non-approximation keyword arguments to registered operators;
`Param` references are bound recursively without modifying the query. Context-only
operators still work. Named UQ/approximation controls remain reserved builder
arguments. Built-in PageRank now accepts explicit `weight`, `alpha`, `tol`,
`max_iter`, `personalization`, `nstart`, and `dangling` parameters.

`having()` applies lookup comparisons to computed columns after computation and
before grouping/top-k/limit. It compares uncertainty dictionaries by mean and
does not write metrics to graph attributes. `filter_expr()` now sees computed
columns at the same stage. Ordinary `where()` retains its pre-compute semantics.

```python
Q.nodes().compute("node_attribute", name="score", alias="score").having(
    score__gte=0.5
).order_by("-score").limit(10).execute(net)
```

`layer_centrality` computes each layer independently; `collapsed_centrality`
sums parallel intralayer channels in each layer and averages over layers where
the physical endpoint pair is observed. Absent layers are not zero observations.
Both retain directed arcs and isolates. Interlayer edges are excluded from these
two operators. Supported measures are PageRank, degree, betweenness, and
closeness centrality (use their full `*_centrality` names).

```python
comparison = (
    Q.nodes()
    .compute("layer_centrality", alias="layer_pr", measure="pagerank")
    .compute("collapsed_centrality", alias="collapsed_pr", measure="pagerank")
    .across_layers(median_pr="median(layer_pr)", collapsed_pr="mean(collapsed_pr)")
    .mutate(ratio=lambda row: row["median_pr"] / row["collapsed_pr"])
    .order_by("-ratio").limit(10).execute(net)
)
```

`across_layers()` uses native summary aggregates and preserves physical ID types;
only observed replicas contribute. Aggregated rows can be sorted after reduction.

`community(scope="per_layer")`, or `per_layer().community()`, partitions selected
layers independently without writing to the source network. Global community
queries also respect layer selection. Per-layer partition UQ reuses the canonical
UQ runner. `top_community_probability` is the fraction of runs in which a replica
belongs to one of the largest `top_k` communities (default two). Exactly k
communities are selected; ties retain partition encounter order. Seeds including
zero are honored, and progress logs identify layers and replicates.

```python
stable = (
    Q.nodes().per_layer()
    .community(method="louvain", n_iterations=3, top_k=2, random_state=0)
    .uq(method="seed", n_samples=3, seed=0)
    .compute("layer_centrality", measure="degree_centrality", alias="degree_score")
    .having(top_community_probability=1, degree_score__gte=0.01)
    .top_k(10, "degree_score").execute(net, progress=True)
)
```

The per-layer handler consumes partition UQ, so the additional degree computation
above is deterministic, not a degree confidence interval. Community metadata
contains one list of community sizes per layer and replicate, plus stability
summaries. `result.community_size_summary()` reports pooled mean/std size and
per-run mean/std counts for each layer, with population standard deviation
(`ddof=0`). Seed UQ varies algorithm randomness; perturbation requires a noise
model. Existing bootstrap partition UQ still warns and falls back to seed
variation; no real bootstrap guarantee is claimed here.

`QueryResult.histogram()` plots selected finite values, uses uncertainty means,
and supports logarithmic bins/counts without changing the Matplotlib backend.
Log-x omits nonpositive values. `report_pdf()` produces a paginated result table
and a query/provenance appendix, using an explicit builder expression or captured
AST rather than inventing a partial DSL expression.

```python
comparison.histogram("ratio", bins=30, log_x=True)
comparison.report_pdf("rep.pdf", title="Centrality comparison")
```

## Historical custom operator inventory

The following were session-local registrations used to produce the original
MLKing analyses and 50-analysis PDF; they are not promised as native measures.
Their temporary source was deleted after the report, so the original snippets
are not independently reproducible without recreating registrations.

| Operator | Purpose |
|---|---|
| `collect_community_samples` | Weighted Louvain on each layer's undirected projection for seeds 42, 43, 44; one size observation per layer/run/community. |
| `read_community_size` | Reads sizes from the derived community-observation network for DSL mean/std aggregation. |
| `build_multiplex_profile` | Prepares 50 layer/cross-layer report statistics, including explicitly sampled paths/betweenness. |
| `multiplex_stat_<metric_key>` | Family of readers over prepared statistics, formerly needed because compute kwargs were dropped. |
| `read_report_value` | Reads prepared report rows through a query before PDF rendering. |

Earlier operators computed weighted PageRank, cross-layer medians, directed
degree centrality, and repeated top-two membership. Their exact registered names
were not retained; they are documented by function rather than guessed names.

Reusable `layer_centrality`, `collapsed_centrality`, and `node_attribute` replace
the corresponding centrality/attribute workarounds. `having()`, `across_layers()`,
and per-layer community/UQ replace the selection/aggregation/stability glue.
The full set of 50 component, overlap, community, and sampled-path analyses was
explicitly excluded from this PR's native-operator scope. Precomputed profile
readers remain valid custom operators, now configurable by keyword arguments.
