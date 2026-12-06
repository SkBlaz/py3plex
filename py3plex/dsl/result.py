"""Query result container for DSL v2.

This module provides a rich result object that supports multiple export formats
and includes metadata about the query execution.
"""

from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Union, Tuple
import json

if TYPE_CHECKING:
    import numpy as np


# Tolerance for matching quantile keys when finding CI bounds
_QUANTILE_TOLERANCE = 0.01

# Explanation attribute names that contain complex data structures
_EXPLANATION_ATTRS = {
    "attribution",  # Shapley result dictionary
    "top_neighbors",  # List of dicts
    "layers_present",  # List of strings
}


def _copy_complete_graph(graph: Any) -> Any:
    """Copy standard NetworkX storage in the same order as ``Graph.copy``.

    Attribute dictionaries are shallow copies, matching NetworkX. Subclasses
    retain their factory and copy hooks through the normal implementation.
    """
    import networkx as nx

    if type(graph) not in (nx.Graph, nx.DiGraph, nx.MultiGraph, nx.MultiDiGraph):
        return graph.copy()
    if any(type(attrs) is not dict for attrs in graph._node.values()):
        return graph.copy()
    result = graph.__class__()
    result.graph.update(graph.graph)
    result._node.update((node, attrs.copy()) for node, attrs in graph._node.items())
    result._adj.update((node, {}) for node in graph)
    directed = graph.is_directed()
    if directed:
        result._pred.update((node, {}) for node in graph)
    reverse = result._pred if directed else result._adj
    for source, neighbors in graph._adj.items():
        for target, data in neighbors.items():
            if graph.is_multigraph():
                keys = result._adj[source].get(target)
                if keys is None:
                    keys = {}
                    result._adj[source][target] = keys
                    reverse[target][source] = keys
                for key, attrs in data.items():
                    if type(attrs) is not dict:
                        return graph.copy()
                    keys[key] = attrs.copy()
            else:
                if type(data) is not dict:
                    return graph.copy()
                attrs = data.copy()
                result._adj[source][target] = attrs
                reverse[target][source] = attrs
    return result


def _json_safe(value: Any) -> Any:
    """Convert common scientific Python values to JSON-compatible values."""
    if isinstance(value, dict):
        converted = {}
        for key, item in value.items():
            json_key = key if isinstance(key, str) else json.dumps(
                _json_safe(key), separators=(",", ":")
            )
            if json_key in converted:
                raise ValueError(
                    f"JSON key collision for {json_key!r}; distinct identifiers "
                    "cannot be represented safely. Use to_pandas() for row-aligned export."
                )
            converted[json_key] = _json_safe(item)
        return converted
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, set):
        return [_json_safe(item) for item in sorted(value, key=repr)]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if hasattr(value, "to_json_dict"):
        return _json_safe(value.to_json_dict())
    if hasattr(value, "tolist"):
        return _json_safe(value.tolist())
    if hasattr(value, "item"):
        return _json_safe(value.item())
    return repr(value)


def _expand_embeddings_into_df(
    df: Any,
    embeddings: Dict[str, Any],
    items: List[Any],
    prefix: str,
) -> Any:
    """Expand an embedding matrix into per-dimension columns in *df*.

    Args:
        df: Existing pandas DataFrame.
        embeddings: Mapping from kind (``"node"`` or ``"edge"``) to numpy
            array of shape ``(n, dim)``.
        items: Ordered list of node/edge identifiers aligned with the
            embedding rows.
        prefix: Column name prefix (e.g. ``"emb_"``).

    Returns:
        Updated DataFrame with additional ``prefix{i}`` columns.
    """
    import numpy as np
    import pandas as pd

    key = "node" if "node" in embeddings else "edge"
    if key not in embeddings:
        return df

    matrix = np.asarray(embeddings[key])
    if matrix.ndim != 2 or len(matrix) != len(items):
        return df

    dim = matrix.shape[1]
    emb_cols = {f"{prefix}{i}": matrix[:, i].tolist() for i in range(dim)}
    emb_df = pd.DataFrame(emb_cols, index=range(len(items)))

    # Reset index for safe concat
    df = df.reset_index(drop=True)
    return pd.concat([df, emb_df], axis=1)


def _expand_explanation_value(attr_name: str, value: Any) -> Dict[str, Any]:
    """Expand an explanation value for pandas DataFrame.

    For simple values (int, float, str, None), returns as-is.
    For complex values (list, dict), converts to JSON string for DataFrame compatibility.

    Args:
        attr_name: Attribute name
        value: The explanation value

    Returns:
        Dictionary with the attribute name and processed value
    """
    import json

    if value is None:
        return {attr_name: None}
    elif isinstance(value, (int, float, str, bool)):
        return {attr_name: value}
    elif isinstance(value, list):
        # Convert list to JSON string for DataFrame
        # Special case: if it's a list of simple types, keep as list (converted to string)
        if all(isinstance(item, (int, float, str, bool, type(None))) for item in value):
            return {attr_name: str(value)}
        # For complex lists (e.g., list of dicts), convert to JSON
        return {attr_name: json.dumps(value)}
    elif isinstance(value, dict):
        # Convert dict to JSON string
        return {attr_name: json.dumps(_json_safe(value))}
    else:
        # Fallback: convert to string
        return {attr_name: str(value)}


def _expand_uncertainty_value(
    attr_name: str, value: Any, ci_level: float = 0.95, expand_samples: bool = False
) -> Dict[str, Any]:
    """Expand an uncertainty value into multiple columns.

    Args:
        attr_name: Base attribute name (e.g., "degree")
        value: The value (may be dict with uncertainty info or scalar)
        ci_level: Confidence interval level (default: 0.95)
        expand_samples: If True, include raw samples as JSON string (default: False)

    Returns:
        Dictionary with expanded columns
    """
    import json
    
    result = {}

    # Always include the point estimate
    if isinstance(value, dict) and "mean" in value:
        ci_level = value.get("ci_level", ci_level)
        result[attr_name] = value["mean"]

        # Add std if available
        if "std" in value:
            result[f"{attr_name}_std"] = value["std"]
        else:
            result[f"{attr_name}_std"] = None

        # Add CI bounds if quantiles are available
        quantiles = value.get("quantiles", {})
        if quantiles:
            # Calculate quantile keys for the CI level
            lower_q = (1 - ci_level) / 2
            upper_q = 1 - (1 - ci_level) / 2

            # Find closest available quantiles
            ci_low = value.get("ci_low", quantiles.get(lower_q))
            ci_high = value.get("ci_high", quantiles.get(upper_q))

            # If exact quantiles not found, try to find closest
            if ci_low is None or ci_high is None:
                sorted_qs = sorted(quantiles.keys())
                if sorted_qs:
                    # Find closest lower quantile (within tolerance)
                    lower_candidates = [
                        q for q in sorted_qs if q <= lower_q + _QUANTILE_TOLERANCE
                    ]
                    if lower_candidates:
                        ci_low = quantiles[lower_candidates[-1]]

                    # Find closest upper quantile (within tolerance)
                    upper_candidates = [
                        q for q in sorted_qs if q >= upper_q - _QUANTILE_TOLERANCE
                    ]
                    if upper_candidates:
                        ci_high = quantiles[upper_candidates[0]]

            # Convert CI level to percentage for column names (e.g., 0.95 -> ci95)
            ci_pct = f"{ci_level * 100:.12g}"

            result[f"{attr_name}_ci{ci_pct}_low"] = ci_low
            result[f"{attr_name}_ci{ci_pct}_high"] = ci_high

            # Calculate width if both bounds available
            if ci_low is not None and ci_high is not None:
                result[f"{attr_name}_ci{ci_pct}_width"] = ci_high - ci_low
            else:
                result[f"{attr_name}_ci{ci_pct}_width"] = None
        else:
            # No quantiles - set CI columns to None
            ci_pct = f"{ci_level * 100:.12g}"
            result[f"{attr_name}_ci{ci_pct}_low"] = None
            result[f"{attr_name}_ci{ci_pct}_high"] = None
            result[f"{attr_name}_ci{ci_pct}_width"] = None
        
        # Add raw samples if requested
        if expand_samples and "samples" in value and value["samples"] is not None:
            try:
                result[f"{attr_name}_samples"] = json.dumps(value["samples"])
            except (TypeError, ValueError):
                result[f"{attr_name}_samples"] = None
    else:
        # Deterministic value - just use as-is
        result[attr_name] = value
        # Set uncertainty columns to None or 0
        ci_pct = f"{ci_level * 100:.12g}"
        result[f"{attr_name}_std"] = 0.0 if value is not None else None
        result[f"{attr_name}_ci{ci_pct}_low"] = value
        result[f"{attr_name}_ci{ci_pct}_high"] = value
        result[f"{attr_name}_ci{ci_pct}_width"] = 0.0 if value is not None else None

    return result


class QueryResult:
    """Rich result object from DSL query execution.

    Provides access to query results with multiple export formats and
    execution metadata.

    Attributes:
        target: 'nodes' or 'edges'
        items: Sequence of node/edge identifiers
        attributes: Dictionary of computed attributes (column -> values or dict)
        meta: Metadata about the query execution
        computed_metrics: Set of metrics that were computed during query execution
        sensitivity_result: Optional sensitivity analysis results (SensitivityResult)
    """

    def __init__(
        self,
        target: str,
        items: List[Any],
        attributes: Optional[Dict[str, Union[List[Any], Dict[Any, Any]]]] = None,
        meta: Optional[Dict[str, Any]] = None,
        computed_metrics: Optional[set] = None,
    ):
        """Initialize QueryResult.

        Args:
            target: 'nodes' or 'edges'
            items: List of node/edge identifiers
            attributes: Dictionary mapping attribute names to value lists
            meta: Optional metadata dictionary
            computed_metrics: Optional set of metrics computed during execution
        """
        self.target = target
        self.items = items
        self.attributes = attributes or {}
        self.meta = meta or {}
        self.computed_metrics = computed_metrics or set()
        self.sensitivity_result = (
            None  # Will be set by executor if sensitivity is requested
        )
        # Embedding matrices stored here by _execute_embedding
        self.embeddings: Dict[str, Any] = {}

    @property
    def provenance(self) -> Optional[Dict[str, Any]]:
        """Get provenance information from metadata.

        Returns:
            Provenance dictionary if available, None otherwise
        """
        return self.meta.get("provenance")

    def histogram(
        self,
        column: str,
        bins: int = 30,
        log_x: bool = False,
        log_y: bool = False,
        ax: Optional[Any] = None,
    ) -> Any:
        """Plot finite result values, comparing uncertainty columns by mean.

        Args:
            column: Result column to plot.
            bins: Number of histogram bins.
            log_x: Use logarithmic bin edges and x scale; omit nonpositive values.
            log_y: Use logarithmic counts.
            ax: Optional Matplotlib axes; otherwise create an unregistered figure.

        Returns:
            Matplotlib axes. Does not show, save, or change the global backend.
        """
        from .reporting import histogram

        return histogram(self, column, bins, log_x, log_y, ax)

    def community_size_summary(self) -> Any:
        """Summarize per-layer community-size samples as a pandas DataFrame.

        Community sizes are pooled over recorded runs (each community is one
        observation). Counts are summarized across runs. Standard deviations
        use ddof=0. This describes partition samples, not selected node rows.

        Returns:
            Columns layer, mean_size, std_size, mean_count, std_count, n_runs.
        """
        import numpy as np
        import pandas as pd
        from .errors import DslExecutionError

        detection = self.meta.get("community_detection", {})
        if detection.get("scope") != "per_layer":
            raise DslExecutionError(
                "community_size_summary() requires per-layer communities."
            )
        rows = []
        for layer, data in detection["layers"].items():
            samples = data["community_sizes"]
            sizes = [size for sample in samples for size in sample]
            counts = [len(sample) for sample in samples]
            rows.append(
                {
                    "layer": layer,
                    "mean_size": float(np.mean(sizes)) if sizes else None,
                    "std_size": float(np.std(sizes)) if sizes else None,
                    "mean_count": float(np.mean(counts)) if counts else None,
                    "std_count": float(np.std(counts)) if counts else None,
                    "n_runs": len(samples),
                }
            )
        return pd.DataFrame(
            rows,
            columns=[
                "layer",
                "mean_size",
                "std_size",
                "mean_count",
                "std_count",
                "n_runs",
            ],
        )

    def report_pdf(
        self,
        path: Union[str, Path],
        title: str = "Network analysis",
        columns: Optional[List[str]] = None,
        dsl: Optional[str] = None,
    ) -> Path:
        """Export a paginated PDF table with query and provenance metadata.

        Args:
            path: Destination PDF path.
            title: Report title.
            columns: Columns to include (default: all exported columns).
            dsl: Executable builder expression to display. If omitted, include
                the captured AST; never infer an incomplete query string.

        Returns:
            The written path. Requires existing optional pandas/Matplotlib support.
        """
        from .reporting import report_pdf

        return report_pdf(self, path, title, columns, dsl)

    @property
    def is_replayable(self) -> bool:
        """Check if this result has replayable provenance.

        Returns:
            True if result can be replayed deterministically
        """
        prov = self.provenance
        if not prov:
            return False

        # Check for replayable mode
        mode = prov.get("mode")
        if mode != "replayable":
            return False

        # Check for required fields
        query_info = prov.get("query", {})
        if not query_info.get("ast_serialized"):
            return False

        # Check for network capture
        network_capture = prov.get("network_capture", {})
        has_snapshot = (
            network_capture.get("snapshot_data") is not None
            or network_capture.get("snapshot_external_path") is not None
            or network_capture.get("delta_ops") is not None
        )

        return has_snapshot

    @property
    def sensitivity_curves(self) -> Optional[Dict[str, Any]]:
        """Get sensitivity curves if sensitivity analysis was run.

        Returns:
            Dictionary of stability curves keyed by metric name, or None
        """
        if self.sensitivity_result is not None:
            return self.sensitivity_result.curves
        return None

    @property
    def has_sensitivity(self) -> bool:
        """Check if this result includes sensitivity analysis.

        Returns:
            True if sensitivity results are available
        """
        return self.sensitivity_result is not None

    def replay(
        self, backend: Optional[Any] = None, strict: bool = True
    ) -> "QueryResult":
        """Replay this query to reproduce the result.

        Reconstructs the network and query from provenance, then re-executes
        to produce a new QueryResult. With replayable provenance, the new
        result should match this one deterministically.

        Args:
            backend: Optional backend override (not currently used)
            strict: If True, enforce strict version compatibility checks

        Returns:
            New QueryResult from replayed query

        Raises:
            ValueError: If result is not replayable
            ReplayError: If replay fails
        """
        if not self.is_replayable:
            raise ValueError(
                "Result is not replayable. Provenance mode must be 'replayable' "
                "with captured network snapshot and serialized AST."
            )

        # Import replay functionality
        from py3plex.provenance.schema import ProvenanceSchema
        from py3plex.provenance.replay import replay_query, ReplayError

        try:
            # Reconstruct provenance schema
            prov_dict = self.provenance
            prov_schema = ProvenanceSchema.from_dict(prov_dict)

            # Replay query
            result = replay_query(prov_schema, strict=strict)
            return result

        except Exception as e:
            if isinstance(e, ReplayError):
                raise
            raise ReplayError(f"Failed to replay query: {e}")

    def export_bundle(
        self,
        path: Union[str, "Path"],
        compress: bool = True,
        include_results: bool = True,
    ) -> None:
        """Export this result with provenance as a portable bundle.

        Creates a file or directory containing:
        - Provenance metadata (query, network, seeds, environment)
        - Optionally, the query results
        - Network snapshot if needed for replay

        Args:
            path: Output file path (will add .json or .json.gz extension)
            compress: Whether to compress the bundle with gzip
            include_results: Whether to include result data in bundle

        Raises:
            BundleError: If export fails
        """
        from py3plex.provenance.bundle import export_bundle as _export_bundle

        _export_bundle(self, path, compress=compress, include_results=include_results)

    @property
    def nodes(self) -> List[Any]:
        """Get nodes (raises if target is not 'nodes')."""
        if self.target != "nodes":
            raise ValueError(f"Cannot access nodes - target is '{self.target}'")
        return self.items

    @property
    def edges(self) -> List[Any]:
        """Get edges (raises if target is not 'edges')."""
        if self.target != "edges":
            raise ValueError(f"Cannot access edges - target is '{self.target}'")
        return self.items

    @property
    def count(self) -> int:
        """Get number of items in result."""
        return len(self.items)

    def __len__(self) -> int:
        """Return number of items."""
        return len(self.items)

    def __iter__(self):
        """Iterate over items."""
        return iter(self.items)

    def show(self) -> None:
        """Print the result items and their attributes as a text table.

        Rows follow ``items`` order. Dictionary-backed attributes are looked
        up by item; positional attributes are aligned with ``items``. Use
        the builder's ``head()`` or ``limit()`` to restrict the result before
        displaying it.
        """
        item_column = "item"
        while item_column in self.attributes:
            item_column = "_" + item_column
        columns = [item_column, *self.attributes]
        rows = []
        for index, item in enumerate(self.items):
            row = [str(item)]
            for values in self.attributes.values():
                if isinstance(values, dict):
                    try:
                        value = values.get(item)
                    except TypeError:
                        value = None
                else:
                    value = values[index] if index < len(values) else None
                row.append(str(value))
            rows.append(row)

        widths = [
            max(len(column), *(len(row[index]) for row in rows))
            if rows else len(column)
            for index, column in enumerate(columns)
        ]
        print(
            "  ".join(
                column.ljust(width) for column, width in zip(columns, widths)
            ).rstrip()
        )
        print("  ".join("-" * width for width in widths))
        for row in rows:
            print(
                "  ".join(
                    value.ljust(width) for value, width in zip(row, widths)
                ).rstrip()
            )

    # QueryBuilder-only methods that users often call after `.execute(...)`.
    # Keep this list aligned with high-frequency user-facing QueryBuilder chain methods.
    # It intentionally focuses on common mistakes rather than mirroring every builder API.
    _BUILDER_ONLY_METHODS = {
        "where",
        "compute",
        "order_by",
        "per_layer",
        "per_layer_pair",
        "coverage",
        "from_layers",
        "limit",
        "top_k",
        "group_by",
        "end_grouping",
        "execute",
    }

    def _raise_builder_method_error(self, method_name: str) -> None:
        """Raise pedagogical error for builder-only method misuse on QueryResult."""
        from .errors import DslExecutionError

        raise DslExecutionError(
            f"Cannot call .{method_name}() on QueryResult",
            intent="Continue building your DSL query before execution",
            why_failed=(
                ".execute() returns a QueryResult, which is an immutable result object. "
                "Builder methods like .where(), .compute(), and .order_by() must be called "
                "on QueryBuilder before .execute()."
            ),
            examples=[
                "Q.nodes().where(degree__gt=3).compute('degree').execute(net)",
                "result = Q.nodes().execute(net); df = result.to_pandas()",
            ],
            pitfall=(
                "A query has two phases: build (Q... chain) and result handling "
                "(QueryResult export/inspection). Don't mix them in one chain."
            ),
        )

    def __getattr__(self, name: str) -> Any:
        """Catch common QueryBuilder-method calls on QueryResult with clear guidance."""
        if name in self._BUILDER_ONLY_METHODS:
            self._raise_builder_method_error(name)
        raise AttributeError(f"'{self.__class__.__name__}' object has no attribute '{name}'")

    @property
    def benchmark(self):
        """Get benchmark result helper.

        Provides convenient access to benchmark-specific views like
        leaderboards, summaries, and traces.

        Returns:
            BenchmarkResultHelper instance

        Raises:
            ValueError: If result does not contain benchmark data

        Example:
            >>> res = B.community().on(net).algorithms("louvain").execute()
            >>> leaderboard = res.benchmark.leaderboard()
            >>> summary = res.benchmark.summary()
            >>> trace = res.benchmark.trace("autocommunity")
        """
        from py3plex.dsl.benchmark_result import BenchmarkResultHelper

        return BenchmarkResultHelper(self)

    def has_uq(self, column: str) -> bool:
        """Check if a column contains UQ information.
        
        Args:
            column: Name of the column to check
            
        Returns:
            True if the column contains UQ dicts, False otherwise
        """
        if column not in self.attributes:
            return False

        values = self.attributes[column]

        # Check if it's a dict-style column
        if isinstance(values, dict):
            # Check first value
            first_val = next(iter(values.values()), None)
            return isinstance(first_val, dict) and ("mean" in first_val or "value" in first_val)

        # Check if it's a list-style column
        if isinstance(values, list) and values:
            first_val = values[0]
            return isinstance(first_val, dict) and ("mean" in first_val or "value" in first_val)

        return False

    @property
    def uq_columns(self) -> List[str]:
        """Get list of columns that contain UQ information.
        
        Returns:
            List of column names containing UQ dicts
        """
        return [col for col in self.attributes.keys() if self.has_uq(col)]

    def to_pandas(
        self,
        multiindex: bool = False,
        include_grouping: bool = True,
        expand_uncertainty: bool = False,
        expand_explanations: bool = False,
        expand_samples: bool = False,
        expand_embeddings: bool = False,
        embedding_prefix: str = "emb_",
    ):
        """Export results to pandas DataFrame.

        For node queries: returns ``id`` column plus computed attribute columns.
        For edge queries: returns ``source``, ``target``, ``source_layer``,
        ``target_layer``, ``weight`` columns plus computed attribute columns.

        Args:
            multiindex: If True and grouping metadata is present, set DataFrame index
                       to the grouping keys (e.g., ["layer"] or ["src_layer", "dst_layer"])
            include_grouping: If True and grouping metadata is present, ensure grouping
                            key columns are included in the DataFrame
            expand_uncertainty: If True, expand uncertainty metrics into multiple columns:
                              - metric (point estimate/mean)
                              - metric_std (standard deviation)
                              - metric_ci95_low (95% CI lower bound)
                              - metric_ci95_high (95% CI upper bound)
                              - metric_ci95_width (CI width)
                              - p_present (if available from propagate mode)
                              - p_selected (if available from propagate mode with selection)
                              - rank_uq_* (if available from propagate mode with selection)
            expand_explanations: If True, expand explanation fields into columns.
                               Explanations are attached via .explain() in the query.
                               Fields like top_neighbors (list) are converted to JSON strings.
            expand_samples: If True, include raw sample arrays from UQ results as JSON strings.
                          Only applies when expand_uncertainty=True. Default False to avoid 
                          overwhelming output.

        Returns:
            pandas.DataFrame with items and computed attributes

        Raises:
            ImportError: If pandas is not available

        Example:
            >>> result = Q.nodes().uq(UQ.fast()).compute("degree").execute(net)
            >>> df = result.to_pandas(expand_uncertainty=True)
            >>> # df now has columns: id, layer, degree, degree_std, degree_ci95_low, degree_ci95_high, degree_ci95_width

            >>> result = Q.nodes().explain().compute("degree").execute(net)
            >>> df = result.to_pandas(expand_explanations=True)
            >>> # df now has explanation columns: community_id, community_size, top_neighbors, etc.
        """
        try:
            import pandas as pd
        except ImportError:
            raise ImportError(
                "pandas is required for to_pandas(). Install with: pip install pandas"
            )

        if self.target == "paths":
            rows = [dict(item) if isinstance(item, dict) else {"value": item} for item in self.items]
            df = pd.DataFrame(rows)
            if expand_embeddings:
                df = _expand_embeddings_into_df(df, self.embeddings, self.items, embedding_prefix)
            return df

        if self.target == "closure":
            rows = [dict(item) if isinstance(item, dict) else {"value": item} for item in self.items]
            df = pd.DataFrame(rows)
            if expand_embeddings:
                df = _expand_embeddings_into_df(df, self.embeddings, self.items, embedding_prefix)
            return df

        if self.target == "communities":
            # Build community dataframe
            rows = []
            for comm_id in self.items:
                row = {"community_id": comm_id}

                # Add computed attributes
                for attr_name, values in self.attributes.items():
                    if isinstance(values, dict):
                        if comm_id in values:
                            value = values[comm_id]

                            if expand_uncertainty:
                                # Expand uncertainty into multiple columns
                                expanded = _expand_uncertainty_value(attr_name, value, expand_samples=expand_samples)
                                row.update(expanded)
                            else:
                                row[attr_name] = value
                        else:
                            if expand_uncertainty:
                                # Add None for all expanded columns
                                ci_pct = 95  # Default CI level
                                row[attr_name] = None
                                row[f"{attr_name}_std"] = None
                                row[f"{attr_name}_ci{ci_pct}_low"] = None
                                row[f"{attr_name}_ci{ci_pct}_high"] = None
                                row[f"{attr_name}_ci{ci_pct}_width"] = None
                            else:
                                row[attr_name] = None
                    else:
                        # If values is a list, use index
                        idx = self.items.index(comm_id)
                        if idx < len(values):
                            value = values[idx]

                            if expand_uncertainty:
                                # Expand uncertainty into multiple columns
                                expanded = _expand_uncertainty_value(attr_name, value, expand_samples=expand_samples)
                                row.update(expanded)
                            else:
                                row[attr_name] = value
                        else:
                            if expand_uncertainty:
                                # Add None for all expanded columns
                                ci_pct = 95  # Default CI level
                                row[attr_name] = None
                                row[f"{attr_name}_std"] = None
                                row[f"{attr_name}_ci{ci_pct}_low"] = None
                                row[f"{attr_name}_ci{ci_pct}_high"] = None
                                row[f"{attr_name}_ci{ci_pct}_width"] = None
                            else:
                                row[attr_name] = None

                rows.append(row)

            df = pd.DataFrame(rows)

            # Apply grouping metadata if present
            if include_grouping and "grouping" in self.meta:
                grouping_info = self.meta["grouping"]
                if multiindex and "group_by" in grouping_info:
                    # Set multiindex using grouping keys
                    index_cols = grouping_info["group_by"]
                    # Only set index if all keys exist in the dataframe
                    if all(col in df.columns for col in index_cols):
                        df = df.set_index(index_cols)

            if expand_embeddings:
                df = _expand_embeddings_into_df(df, self.embeddings, self.items, embedding_prefix)
            return df

        elif self.target == "edges" and not (self.meta.get("grouping") or {}).get(
            "aggregated"
        ):
            # Build edge dataframe with standard columns
            rows = []
            for edge in self.items:
                if isinstance(edge, tuple) and len(edge) >= 2:
                    if (
                        len(edge) == 4
                        and not isinstance(edge[2], dict)
                        and not isinstance(edge[3], dict)
                    ):
                        source, target = (edge[0], edge[2]), (edge[1], edge[3])
                        edge_keys = (edge, (source, target), (edge[0], edge[1]))
                    else:
                        source, target = edge[0], edge[1]
                        edge_keys = ((source, target),)
                    row = {}

                    # Extract source and target info
                    if isinstance(source, tuple) and len(source) >= 2:
                        row["source"] = source[0]
                        row["source_layer"] = source[1]
                    else:
                        row["source"] = source
                        row["source_layer"] = None

                    if isinstance(target, tuple) and len(target) >= 2:
                        row["target"] = target[0]
                        row["target_layer"] = target[1]
                    else:
                        row["target"] = target
                        row["target_layer"] = None

                    # Extract weight from edge data
                    if len(edge) >= 3 and isinstance(edge[2], dict):
                        row["weight"] = edge[2].get("weight", 1.0)
                    else:
                        row["weight"] = 1.0

                    # Add computed attributes
                    for attr_name, values in self.attributes.items():
                        if isinstance(values, dict):
                            # Prefer the full identity before compatible endpoint keys.
                            edge_key = next(
                                (key for key in edge_keys if key in values), None
                            )
                            if edge_key is not None:
                                value = values[edge_key]

                                if expand_uncertainty:
                                    # Expand uncertainty into multiple columns
                                    expanded = _expand_uncertainty_value(
                                        attr_name, value
                                    )
                                    row.update(expanded)
                                else:
                                    # Preserve uncertainty dictionaries unless explicitly expanded.
                                    row[attr_name] = value
                            else:
                                if expand_uncertainty:
                                    # Add None for all expanded columns
                                    ci_pct = 95  # Default CI level
                                    row[attr_name] = None
                                    row[f"{attr_name}_std"] = None
                                    row[f"{attr_name}_ci{ci_pct}_low"] = None
                                    row[f"{attr_name}_ci{ci_pct}_high"] = None
                                    row[f"{attr_name}_ci{ci_pct}_width"] = None
                                else:
                                    row[attr_name] = None
                        else:
                            # If values is a list, use index
                            idx = self.items.index(edge)
                            if idx < len(values):
                                value = values[idx]

                                if expand_uncertainty:
                                    # Expand uncertainty into multiple columns
                                    expanded = _expand_uncertainty_value(
                                        attr_name, value
                                    )
                                    row.update(expanded)
                                else:
                                    # Preserve uncertainty dictionaries unless explicitly expanded.
                                    row[attr_name] = value
                            else:
                                if expand_uncertainty:
                                    # Add None for all expanded columns
                                    ci_pct = 95  # Default CI level
                                    row[attr_name] = None
                                    row[f"{attr_name}_std"] = None
                                    row[f"{attr_name}_ci{ci_pct}_low"] = None
                                    row[f"{attr_name}_ci{ci_pct}_high"] = None
                                    row[f"{attr_name}_ci{ci_pct}_width"] = None
                                else:
                                    row[attr_name] = None

                    rows.append(row)

            df = pd.DataFrame(rows)

            # Apply grouping metadata if present
            if include_grouping and "grouping" in self.meta:
                grouping_info = self.meta["grouping"]
                if multiindex and grouping_info.get("keys"):
                    # Set multiindex using grouping keys
                    index_cols = grouping_info["keys"]
                    # Only set index if all keys exist in the dataframe
                    if all(col in df.columns for col in index_cols):
                        df = df.set_index(index_cols)

            if expand_embeddings:
                df = _expand_embeddings_into_df(df, self.embeddings, self.items, embedding_prefix)
            return df

        else:
            # Node dataframe
            rows = []
            grouping = self.meta.get("grouping") or {}
            aggregate_keys = (
                grouping.get("keys", []) if grouping.get("aggregated") else []
            )
            for node_item in self.items:
                row = {}

                # Extract node info - nodes are (node_id, layer) tuples
                if aggregate_keys:
                    values = node_item if len(aggregate_keys) > 1 else (node_item,)
                    if include_grouping:
                        row.update(zip(aggregate_keys, values))
                elif isinstance(node_item, tuple) and len(node_item) >= 2:
                    row["id"] = node_item[0]
                    row["layer"] = node_item[1]
                else:
                    row["id"] = node_item
                    row["layer"] = None

                # Add computed attributes
                for attr_name, values in self.attributes.items():
                    # Check if this is an explanation attribute
                    is_explanation = attr_name in _EXPLANATION_ATTRS or any(
                        attr_name.startswith(prefix)
                        for prefix in ["community_", "layers_", "n_layers_", "top_"]
                    )

                    if isinstance(values, dict):
                        # Use node_item (full tuple) as key
                        if node_item in values:
                            value = values[node_item]

                            # Handle explanations
                            if is_explanation and expand_explanations:
                                # Expand explanation value (converts complex types to JSON strings)
                                expanded = _expand_explanation_value(attr_name, value)
                                row.update(expanded)
                            elif expand_uncertainty and not is_explanation:
                                # Expand uncertainty into multiple columns
                                expanded = _expand_uncertainty_value(attr_name, value, expand_samples=expand_samples)
                                row.update(expanded)
                            else:
                                # Preserve original value
                                row[attr_name] = value
                        else:
                            if expand_uncertainty and not is_explanation:
                                # Add None for all expanded columns
                                ci_pct = 95  # Default CI level
                                row[attr_name] = None
                                row[f"{attr_name}_std"] = None
                                row[f"{attr_name}_ci{ci_pct}_low"] = None
                                row[f"{attr_name}_ci{ci_pct}_high"] = None
                                row[f"{attr_name}_ci{ci_pct}_width"] = None
                            else:
                                row[attr_name] = None
                    else:
                        # If values is a list, use index
                        idx = self.items.index(node_item)
                        if idx < len(values):
                            value = values[idx]

                            # Handle explanations
                            if is_explanation and expand_explanations:
                                expanded = _expand_explanation_value(attr_name, value)
                                row.update(expanded)
                            elif expand_uncertainty and not is_explanation:
                                # Expand uncertainty into multiple columns
                                expanded = _expand_uncertainty_value(attr_name, value, expand_samples=expand_samples)
                                row.update(expanded)
                            else:
                                # Preserve original value
                                row[attr_name] = value
                        else:
                            if expand_uncertainty and not is_explanation:
                                # Add None for all expanded columns
                                ci_pct = 95  # Default CI level
                                row[attr_name] = None
                                row[f"{attr_name}_std"] = None
                                row[f"{attr_name}_ci{ci_pct}_low"] = None
                                row[f"{attr_name}_ci{ci_pct}_high"] = None
                                row[f"{attr_name}_ci{ci_pct}_width"] = None
                            else:
                                row[attr_name] = None

                rows.append(row)

            # Create DataFrame with proper columns even if empty
            if rows:
                df = pd.DataFrame(rows)
            else:
                # Return empty DataFrame with expected columns
                columns = (
                    (aggregate_keys if include_grouping else [])
                    if aggregate_keys
                    else ["id", "layer"]
                ) + list(self.attributes.keys())
                df = pd.DataFrame(columns=columns)

            # Apply grouping metadata if present
            if include_grouping and "grouping" in self.meta:
                grouping_info = self.meta["grouping"]
                if multiindex and grouping_info.get("keys"):
                    # Set multiindex using grouping keys
                    index_cols = grouping_info["keys"]
                    # Only set index if all keys exist in the dataframe
                    if all(col in df.columns for col in index_cols):
                        df = df.set_index(index_cols)

            if expand_embeddings:
                df = _expand_embeddings_into_df(df, self.embeddings, self.items, embedding_prefix)
            return df

    def to_numpy(self, kind: str = "embedding") -> "np.ndarray":
        """Return embedding matrix aligned to ``self.items``.

        Args:
            kind: Currently only ``"embedding"`` is supported.

        Returns:
            numpy.ndarray of shape ``(n_items, dim)``.

        Raises:
            KeyError: If no embeddings have been computed.
            ValueError: If *kind* is not recognised.
        """
        import numpy as np

        if kind != "embedding":
            raise ValueError(f"Unsupported kind={kind!r}. Currently only 'embedding' is supported.")

        key = "node" if self.target == "nodes" else "edge"
        if not self.embeddings or key not in self.embeddings:
            raise KeyError(
                f"No '{key}' embeddings found. Call .embed(...) in the query chain first."
            )
        matrix = self.embeddings[key]
        return np.asarray(matrix)

    def to_networkx(self, network: Optional[Any] = None):
        """Export results to NetworkX graph.

        For node queries: Returns subgraph containing the selected nodes
        For edge queries: Returns subgraph containing the selected edges and their endpoints

        Args:
            network: Optional source network to extract subgraph from

        Returns:
            NetworkX subgraph containing result items, preserving the supplied
            network's graph type (including directed multigraphs).

        Raises:
            ImportError: If networkx is not available
        """
        import networkx as nx

        if network is not None and hasattr(network, "core_network"):
            G = network.core_network
        else:
            # Create new graph with just the items
            G = nx.Graph()
            if self.target == "nodes":
                G.add_nodes_from(self.items)
            else:
                # For edges, add edges with their attributes
                for edge in self.items:
                    if isinstance(edge, tuple) and len(edge) >= 2:
                        u, v = edge[0], edge[1]
                        if len(edge) == 4 and not isinstance(edge[3], dict):
                            u, v = (edge[0], edge[2]), (edge[1], edge[3])
                        attrs = (
                            edge[2]
                            if len(edge) >= 3 and isinstance(edge[2], dict)
                            else {}
                        )
                        G.add_edge(u, v, **attrs)

        # Create subgraph with result items
        if self.target == "nodes":
            if len(self.items) == len(G) and set(self.items) == set(G):
                subgraph = _copy_complete_graph(G)
            else:
                subgraph = G.subgraph(self.items).copy()

            # Attach computed attributes to nodes
            for attr_name, values in self.attributes.items():
                if isinstance(values, dict):
                    for node, val in values.items():
                        if node in subgraph:
                            subgraph.nodes[node][attr_name] = val
                elif isinstance(values, list) or len(values) == len(self.items):
                    for item, val in zip(self.items, values):
                        if item in subgraph:
                            subgraph.nodes[item][attr_name] = val
        else:
            # For edges, create a graph with the selected edges
            # First, collect all nodes involved in selected edges
            nodes_in_edges = set()
            edge_list = []

            for item_index, edge in enumerate(self.items):
                if isinstance(edge, tuple) and len(edge) >= 2:
                    u, v = edge[0], edge[1]
                    if len(edge) == 4 and not isinstance(edge[3], dict):
                        u, v = (edge[0], edge[2]), (edge[1], edge[3])
                    nodes_in_edges.add(u)
                    nodes_in_edges.add(v)
                    edge_key = None
                    if (
                        G.is_multigraph()
                        and (len(edge) == 3 or (len(edge) == 4 and isinstance(edge[3], dict)))
                        and not isinstance(edge[2], dict)
                    ):
                        edge_key = edge[2]

                    # Get edge data from original graph or from edge tuple
                    edge_data = {}
                    if G.has_edge(u, v):
                        # For multigraphs, get_edge_data needs special handling
                        if isinstance(G, nx.MultiGraph):
                            # Get first edge data (multigraphs have multiple edges)
                            all_edge_data = G.get_edge_data(u, v)
                            if all_edge_data:
                                if edge_key is not None:
                                    edge_data = all_edge_data.get(edge_key, {}).copy()
                                else:
                                    # Unkeyed selections retain the first-edge fallback.
                                    first_key = list(all_edge_data.keys())[0]
                                    edge_data = all_edge_data[first_key].copy()
                        else:
                            edge_data = G.get_edge_data(u, v, {})
                            if isinstance(edge_data, dict):
                                edge_data = edge_data.copy()
                    elif len(edge) >= 3 and isinstance(edge[2], dict):
                        edge_data = edge[2].copy()

                    # Resolve metrics for this selected edge before inserting it.
                    # Keyed metrics take precedence over endpoint-pair fallbacks.
                    for attr_name, values in self.attributes.items():
                        if isinstance(values, dict):
                            candidates = [edge]
                            if edge_key is not None:
                                candidates.append((u, v, edge_key))
                            candidates.append((u, v))
                            for candidate in candidates:
                                try:
                                    if candidate in values:
                                        edge_data[attr_name] = values[candidate]
                                        break
                                except TypeError:
                                    # Data-bearing edge IDs include an unhashable dict.
                                    continue
                        elif item_index < len(values):
                            edge_data[attr_name] = values[item_index]

                    edge_list.append((u, v, edge_key, edge_data))

            # Create new graph with selected edges
            if isinstance(G, nx.MultiDiGraph):
                subgraph = nx.MultiDiGraph()
            elif isinstance(G, nx.MultiGraph):
                subgraph = nx.MultiGraph()
            elif isinstance(G, nx.DiGraph):
                subgraph = nx.DiGraph()
            else:
                subgraph = nx.Graph()

            # Add nodes with their attributes
            for node in nodes_in_edges:
                if node in G:
                    subgraph.add_node(node, **G.nodes[node])
                else:
                    subgraph.add_node(node)

            # Add edges with their attributes
            for u, v, key, data in edge_list:
                if subgraph.is_multigraph():
                    subgraph.add_edges_from([(u, v, key, data)])
                else:
                    subgraph.add_edge(u, v, **data)

        return subgraph

    def to_csv(self, path: Union[str, "Path"], **kwargs) -> None:
        """Write result rows to a CSV file.

        Keyword arguments are passed to :meth:`pandas.DataFrame.to_csv`.
        The DataFrame index is omitted by default because result fields
        already identify each row.
        """
        kwargs.setdefault("index", False)
        self.to_pandas().to_csv(path, **kwargs)

    def to_json(self, path: Optional[Union[str, Path]] = None, **kwargs) -> str:
        """Serialize the complete result to JSON, optionally writing it to *path*.

        The JSON object contains ``target``, ``items``, ``attributes``, and
        ``meta`` fields. Keyword arguments are passed to :func:`json.dumps`.
        """
        payload = {
            "target": self.target,
            "items": self.items,
            "attributes": self.attributes,
            "meta": self.meta,
        }
        kwargs.setdefault("indent", 2)
        output = json.dumps(_json_safe(payload), **kwargs)
        if path is not None:
            Path(path).write_text(output, encoding="utf-8")
        return output

    def to_arrow(self):
        """Export results to Apache Arrow table.

        Returns:
            pyarrow.Table with items and computed attributes

        Raises:
            ImportError: If pyarrow is not available
        """
        try:
            import pyarrow as pa
        except ImportError:
            raise ImportError(
                "pyarrow is required for to_arrow(). Install with: pip install pyarrow"
            )

        # Keep node replica identity in separate columns, matching to_pandas().
        # Stringifying the (node, layer) tuple into one id loses the layer as a
        # usable field in downstream Arrow/Parquet analysis.
        if self.target == "nodes":
            data = {
                "id": [item[0] if isinstance(item, tuple) and len(item) >= 2 else item
                       for item in self.items],
                "layer": [item[1] if isinstance(item, tuple) and len(item) >= 2 else None
                          for item in self.items],
            }
        else:
            data = {"id": [str(item) for item in self.items]}

        for attr_name, values in self.attributes.items():
            if isinstance(values, dict):
                data[attr_name] = [values.get(item, None) for item in self.items]
            elif len(values) == len(self.items):
                data[attr_name] = list(values)
            else:
                data[attr_name] = list(values)[:len(self.items)] + [None] * (
                    len(self.items) - len(values)
                )

        return pa.table(data)

    def to_parquet(self, path: str):
        """Export results to Parquet file.

        Args:
            path: Output file path

        Raises:
            ImportError: If pyarrow is not available
        """
        try:
            import pyarrow.parquet as pq
        except ImportError:
            raise ImportError(
                "pyarrow is required for to_parquet(). Install with: pip install pyarrow"
            )

        table = self.to_arrow()
        pq.write_table(table, path)

    def to_dict(self) -> Dict[str, Any]:
        """Export results as a dictionary.

        Returns:
            Dictionary with target, items, attributes, and metadata
        """
        return {
            "target": self.target,
            self.target: self.items,
            "count": len(self.items),
            "computed": self.attributes,
            "meta": self.meta,
        }

    def replica_nodes(self) -> List[Any]:
        """Return replica nodes (node, layer pairs) for node results."""
        if self.target != "nodes":
            raise ValueError("replica_nodes() is only available for node results.")
        return list(self.items)

    def physical_nodes(self) -> List[Any]:
        """Return unique physical nodes for node results."""
        if self.target != "nodes":
            raise ValueError("physical_nodes() is only available for node results.")
        ordered: Dict[Any, bool] = {}
        for item in self.items:
            if isinstance(item, tuple) and len(item) >= 1:
                node_id = item[0]
            else:
                node_id = item
            ordered[node_id] = True
        return list(ordered.keys())

    def summary_dict(self) -> Dict[str, Any]:
        """Return a compact, machine-readable summary for agent workflows."""
        prov = self.meta.get("provenance", {}) if isinstance(self.meta, dict) else {}
        query_prov = prov.get("query", {}) if isinstance(prov, dict) else {}
        random_prov = prov.get("randomness", {}) if isinstance(prov, dict) else {}
        return {
            "target": self.target,
            "count": len(self.items),
            "replica_count": len(self.items) if self.target == "nodes" else None,
            "physical_count": len(self.physical_nodes()) if self.target == "nodes" else None,
            "attributes": sorted(list(self.attributes.keys())),
            "grouping": self.meta.get("grouping") if isinstance(self.meta, dict) else None,
            "warnings": self.meta.get("warnings", []) if isinstance(self.meta, dict) else [],
            "provenance": {
                "seed": random_prov.get("seed"),
                "ast_hash": query_prov.get("ast_hash"),
                "network_fingerprint": prov.get("network_fingerprint"),
                "network_version": prov.get("network_version"),
                "replayable": self.is_replayable,
            },
        }

    def inspect_json(self) -> str:
        """Return stable JSON payload suitable for machine handoff."""
        return json.dumps(self.summary_dict(), sort_keys=True, ensure_ascii=False)

    def canonical_export_dict(self) -> Dict[str, Any]:
        """Return canonical, stable serialization for agent handoff."""
        return {
            "target": self.target,
            "items": self.items,
            "attributes": self.attributes,
            "meta": {
                "grouping": self.meta.get("grouping") if isinstance(self.meta, dict) else None,
                "warnings": self.meta.get("warnings", []) if isinstance(self.meta, dict) else [],
                "provenance": self.meta.get("provenance") if isinstance(self.meta, dict) else None,
            },
            "summary": self.summary_dict(),
        }

    def record_as_experiment(
        self,
        *,
        notes: "Optional[str]" = None,
        tags: "Optional[list]" = None,
        store=None,
        save_table: bool = True,
    ):
        """Record this query result as a trackable experiment.

        Wraps the result in an :class:`~py3plex.experiments.model.Experiment`
        and persists it to the experiment registry store.  The returned object
        can be used to retrieve, reproduce, or export the experiment later.

        Args:
            notes: Free-text annotation attached to the experiment.
            tags: List of string tags for filtering (e.g. ``["baseline", "v2"]``).
            store: Optional :class:`~py3plex.experiments.store.ExperimentStore`
                instance.  If *None* the global default store is used.
            save_table: If ``True`` (default) the result table is serialised
                to an Arrow/Parquet or CSV artifact alongside the metadata.

        Returns:
            :class:`~py3plex.experiments.model.Experiment` with a stable
            deterministic ``id``.

        Raises:
            :exc:`~py3plex.experiments.errors.ArtifactError`: If the artifact
                cannot be persisted.

        Example::

            result = Q.nodes().compute("degree").execute(net)
            exp = result.record_as_experiment(tags=["demo"])
            print(exp.id)
        """
        from py3plex.experiments.runner import ExperimentRunner

        runner = ExperimentRunner(store=store)
        return runner.record_query_result(
            self,
            notes=notes,
            tags=tags or [],
            save_table=save_table,
        )

    def group_summary(self):
        """Return a summary DataFrame with one row per group.

        Returns a pandas DataFrame containing:
        - Grouping key columns (e.g., "layer", "src_layer", "dst_layer")
        - n_items: Number of items (nodes/edges) in each group
        - Any group-level coverage metrics if available

        This method only uses information already present in the result and
        does not recompute expensive measures.

        Returns:
            pandas.DataFrame with one row per group

        Raises:
            ImportError: If pandas is not available
            ValueError: If result does not have grouping metadata
        """
        try:
            import pandas as pd
        except ImportError:
            raise ImportError(
                "pandas is required for group_summary(). Install with: pip install pandas"
            )

        # Check that grouping metadata exists
        if "grouping" not in self.meta:
            from .errors import GroupingError

            raise GroupingError(
                "group_summary() is only defined for grouped results.\n\n"
                "[INTENT] You probably wanted to: summarize groups created by per_layer()/per_layer_pair()\n\n"
                "[ERROR] Why this failed: this QueryResult has no grouping metadata, so there are no groups to summarize.\n\n"
                "[CORRECT] Corrected examples:\n"
                "  1. Q.nodes().per_layer().top_k(5, 'degree').end_grouping().execute(net).group_summary()\n"
                "  2. Q.edges().per_layer_pair().top_k(3, 'weight').end_grouping().execute(net).group_summary()"
            )

        grouping_info = self.meta["grouping"]
        groups = grouping_info.get("groups", [])

        # Build rows from group metadata
        rows = []
        for group_meta in groups:
            row = {}

            # Add grouping key columns
            key_dict = group_meta.get("key", {})
            row.update(key_dict)

            # Add n_items
            row["n_items"] = group_meta.get("n_items", 0)

            # Add any additional metadata (e.g., coverage metrics)
            for k, v in group_meta.items():
                if k not in ("key", "n_items"):
                    row[k] = v

            rows.append(row)

        return pd.DataFrame(rows)

    def counterexample(
        self,
        claim: str,
        params: Optional[Dict[str, Any]] = None,
        seed: int = 42,
        find_minimal: bool = True,
        budget_max_tests: int = 200,
        budget_max_witness_size: int = 500,
        initial_radius: int = 2,
    ) -> Optional[Any]:
        """Find counterexample for a claim using query result.
        
        This is a convenience method that builds a counterexample query from
        the current result's network context.
        
        Args:
            claim: Claim string (e.g., "degree__ge(k) -> pagerank__rank_gt(r)")
            params: Parameter bindings (e.g., {"k": 10, "r": 50})
            seed: Random seed for determinism
            find_minimal: Whether to minimize witness
            budget_max_tests: Maximum violation tests during minimization
            budget_max_witness_size: Maximum witness size (nodes)
            initial_radius: Ego subgraph radius
            
        Returns:
            Counterexample object if found, None otherwise
            
        Raises:
            ValueError: If network context is not available
            CounterexampleNotFound: If no violation exists
            
        Example:
            >>> result = Q.nodes().compute("degree", "pagerank").execute(net)
            >>> cex = result.counterexample(
            ...     claim="degree__ge(k) -> pagerank__rank_gt(r)",
            ...     params={"k": 10, "r": 50},
            ...     seed=42
            ... )
        """
        from py3plex.counterexamples import find_counterexample
        from py3plex.counterexamples.types import Budget

        # Try to get network from meta
        network = self.meta.get("_network")
        if network is None:
            raise ValueError(
                "Network context not available in QueryResult. "
                "Cannot generate counterexample from result alone."
            )

        if params is None:
            params = {}

        budget = Budget(
            max_tests=budget_max_tests,
            max_witness_size=budget_max_witness_size,
        )

        # Extract layers from result if available
        layers = None
        if "layers" in self.meta:
            layers = self.meta["layers"]

        return find_counterexample(
            network=network,
            claim_str=claim,
            params=params,
            layers=layers,
            seed=seed,
            find_minimal=find_minimal,
            budget=budget,
            initial_radius=initial_radius,
        )

    def __repr__(self) -> str:
        """Enhanced representation showing full query context."""
        parts = [f"QueryResult("]
        parts.append(f"  target='{self.target}'")
        parts.append(f"  count={len(self.items)}")

        # Show computed attributes if any
        if self.attributes:
            attr_names = list(self.attributes.keys())
            if len(attr_names) <= 3:
                parts.append(f"  attributes=[{', '.join(repr(a) for a in attr_names)}]")
            else:
                parts.append(f"  attributes=[{', '.join(repr(a) for a in attr_names[:3])}, ... +{len(attr_names)-3} more]")

        # Show computed metrics if tracked
        if self.computed_metrics:
            metrics = sorted(self.computed_metrics)
            if len(metrics) <= 3:
                parts.append(f"  computed=[{', '.join(repr(m) for m in metrics)}]")
            else:
                parts.append(f"  computed=[{', '.join(repr(m) for m in metrics[:3])}, ... +{len(metrics)-3} more]")

        # Show grouping status
        if "grouping" in self.meta:
            grouping_info = self.meta["grouping"]
            if grouping_info:
                group_type = grouping_info.get("type", "unknown")
                n_groups = len(grouping_info.get("groups", []))
                parts.append(f"  grouping='{group_type}' ({n_groups} groups)")

        # Show uncertainty status
        if self.meta.get("has_uncertainty"):
            uq_method = self.meta.get("uq_method", "unknown")
            parts.append(f"  uncertainty='{uq_method}'")

        # Show provenance status
        if self.provenance:
            mode = self.provenance.get("mode", "unknown")
            parts.append(f"  provenance='{mode}'")
            if self.is_replayable:
                parts.append(f"  replayable=True")

        parts.append(")")

        # If single line, use compact format
        result = "\n".join(parts) if len(parts) > 4 else (
            f"QueryResult(target='{self.target}', count={len(self.items)}, "
            f"attributes={list(self.attributes.keys())[:3]}{'...' if len(self.attributes) > 3 else ''})"
        )

        return result

    def join(
        self,
        right: Union["QueryResult", Any],  # Any for QueryBuilder
        on: Union[str, List[str]],
        how: str = "inner",
        suffixes: Tuple[str, str] = ("", "_r"),
    ) -> Any:  # Returns JoinBuilder
        """Join this result with another result or query.

        This is the escape hatch for joining pre-executed results. For most
        cases, prefer using QueryBuilder.join() which is lazy and planner-aware.

        Args:
            right: Right result or query to join with
            on: Column name(s) to join on
            how: Join type ('inner', 'left', 'right', 'outer', 'semi', 'anti')
            suffixes: Tuple of suffixes for name collisions

        Returns:
            JoinBuilder for further chaining and execution

        Examples:
            >>> # Join two pre-computed results
            >>> nodes = Q.nodes().compute("degree").execute(network)
            >>> communities = Q.communities().members().execute(network)
            >>> joined = nodes.join(communities, on=["node", "layer"], how="left")
            >>> result = joined.execute(network)
        """
        from .builder import JoinBuilder

        # Normalize on to list
        if isinstance(on, str):
            on_list = [on]
        else:
            on_list = list(on)

        return JoinBuilder(
            left=self,
            right=right,
            on=tuple(on_list),
            how=how,
            suffixes=suffixes,
        )

    def _to_select_stmt(self):
        """Convert QueryResult to a SelectStmt for join operations.

        This is used internally when joining results. It creates a minimal
        SelectStmt that represents this result.
        """
        from .ast import SelectStmt, Target

        # Determine target from result
        if self.target == "nodes":
            target = Target.NODES
        elif self.target == "edges":
            target = Target.EDGES
        elif self.target == "communities":
            target = Target.COMMUNITIES
        else:
            target = Target.NODES

        # Create minimal SelectStmt (will be materialized from result data)
        return SelectStmt(target=target)

    def explain(self) -> str:
        """Generate human-readable explanation of the query execution.
        
        Shows:
        - Query summary
        - Resolved layers
        - Measures computed
        - Aggregations applied
        - Diagnostics (warnings + info)
        - Suggested next queries
        
        Returns:
            Formatted explanation string
        
        Example:
            >>> result = Q.nodes().compute("degree").execute(net)
            >>> print(result.explain())
        """
        from py3plex.errors import Colors

        lines = []
        use_color = Colors.supports_color()

        # Header
        if use_color:
            lines.append(f"{Colors.BOLD}{Colors.BLUE}Query Explanation{Colors.RESET}")
        else:
            lines.append("Query Explanation")
        lines.append("=" * 60)
        lines.append("")

        # Query summary
        lines.append(f"Target: {self.target}")
        lines.append(f"Results: {len(self.items)} items")
        lines.append("")

        # Layers
        if "layers" in self.meta:
            layers = self.meta["layers"]
            if layers:
                lines.append(f"Layers: {', '.join(sorted(layers))}")
            else:
                lines.append("Layers: all")
            lines.append("")

        # Computed metrics
        if self.computed_metrics:
            lines.append("Computed metrics:")
            for metric in sorted(self.computed_metrics):
                lines.append(f"  - {metric}")
            lines.append("")

        # Grouping
        if "grouping" in self.meta:
            grouping = self.meta["grouping"]
            if grouping:
                lines.append(f"Grouping: {grouping.get('type', 'unknown')}")
                if "keys" in grouping:
                    lines.append(f"  Keys: {', '.join(grouping['keys'])}")
                lines.append("")

        # Diagnostics
        if "diagnostics" in self.meta:
            diag_data = self.meta["diagnostics"]

            if diag_data:
                lines.append("Diagnostics:")
                lines.append("")

                # Handle different formats
                if isinstance(diag_data, list):
                    from py3plex.diagnostics.core import Diagnostic

                    for diag_item in diag_data:
                        if isinstance(diag_item, dict):
                            # Convert dict to Diagnostic object
                            try:
                                diag = Diagnostic.from_dict(diag_item)
                                lines.append(diag.format(use_color=use_color))
                            except Exception:
                                # Fallback to simple dict display
                                lines.append(f"  {diag_item.get('severity', 'info')}: {diag_item.get('message', 'N/A')}")
                        else:
                            # Already a Diagnostic object
                            lines.append(diag_item.format(use_color=use_color))
                        lines.append("")

        # Suggested next queries
        lines.append("Suggested next steps:")
        if not self.computed_metrics:
            lines.append("  - Compute centrality: .compute('degree', 'betweenness_centrality')")
        if "grouping" not in self.meta:
            lines.append("  - Group by layer: .per_layer()")
        if not self.meta.get("has_uncertainty", False):
            lines.append("  - Add uncertainty: .uq(method='bootstrap', n_samples=100)")
        lines.append("  - Export to CSV: .to_pandas().to_csv('results.csv')")

        return "\n".join(lines)

    def debug(self) -> str:
        """Generate detailed debug information about query execution.
        
        Shows:
        - Full AST structure
        - Execution plan
        - Cache hits/misses
        - Backend calls
        - Timing per stage
        - Randomness sources
        
        Returns:
            Formatted debug information
        
        Example:
            >>> result = Q.nodes().compute("degree").execute(net)
            >>> print(result.debug())
        """
        from py3plex.errors import Colors
        import json

        lines = []
        use_color = Colors.supports_color()

        # Header
        if use_color:
            lines.append(f"{Colors.BOLD}{Colors.RED}Query Debug Information{Colors.RESET}")
        else:
            lines.append("Query Debug Information")
        lines.append("=" * 60)
        lines.append("")

        # Basic info
        lines.append(f"Target: {self.target}")
        lines.append(f"Result count: {len(self.items)}")
        lines.append("")

        # AST (if available)
        if "ast" in self.meta:
            lines.append("AST Structure:")
            ast_data = self.meta["ast"]
            if hasattr(ast_data, "to_dict"):
                lines.append(json.dumps(ast_data.to_dict(), indent=2))
            elif isinstance(ast_data, dict):
                lines.append(json.dumps(ast_data, indent=2))
            else:
                lines.append(str(ast_data))
            lines.append("")

        # Execution plan
        if "execution_plan" in self.meta:
            lines.append("Execution Plan:")
            plan = self.meta["execution_plan"]
            if isinstance(plan, dict):
                lines.append(json.dumps(plan, indent=2))
            else:
                lines.append(str(plan))
            lines.append("")

        # Timing information
        if "timing" in self.meta:
            lines.append("Timing:")
            timing = self.meta["timing"]
            for stage, duration in timing.items():
                lines.append(f"  {stage}: {duration:.3f}s")
            lines.append("")

        # Cache information
        if "cache_stats" in self.meta:
            lines.append("Cache Statistics:")
            cache = self.meta["cache_stats"]
            if isinstance(cache, dict):
                lines.append(f"  Hits: {cache.get('hits', 0)}")
                lines.append(f"  Misses: {cache.get('misses', 0)}")
                lines.append(f"  Hit rate: {cache.get('hit_rate', 0.0):.1%}")
            lines.append("")

        # Backend calls
        if "backend_calls" in self.meta:
            lines.append("Backend Calls:")
            calls = self.meta["backend_calls"]
            for call in calls:
                if isinstance(call, dict):
                    lines.append(f"  - {call.get('function', 'unknown')}")
                    if "duration" in call:
                        lines.append(f"    Duration: {call['duration']:.3f}s")
                else:
                    lines.append(f"  - {call}")
            lines.append("")

        # Randomness sources
        if "random_seeds" in self.meta:
            lines.append("Random Seeds:")
            seeds = self.meta["random_seeds"]
            if isinstance(seeds, dict):
                for source, seed in seeds.items():
                    lines.append(f"  {source}: {seed}")
            lines.append("")

        # All metadata (fallback)
        if not any(k in self.meta for k in ["ast", "execution_plan", "timing", "cache_stats", "backend_calls"]):
            lines.append("Available Metadata:")
            for key in sorted(self.meta.keys()):
                if not key.startswith("_"):  # Skip internal keys
                    lines.append(f"  - {key}")
            lines.append("")
            lines.append("(Use .meta[key] to access specific metadata)")

        return "\n".join(lines)

    def explain_plan(self, analyze: bool = False) -> dict:
        """Return a structured description of the optimizer execution plan.

        Parameters
        ----------
        analyze:
            When ``True`` the returned dict will include ``actual_cost``
            values recorded during execution (if available).

        Returns
        -------
        dict with keys:

        * ``logical_plan``  – textual summary of the logical operator tree
        * ``physical_plan`` – serialised physical plan (or ``None``)
        * ``estimated_cost`` – optimizer's pre-execution cost estimate
        * ``actual_cost``   – post-execution actual cost (if *analyze* and
          available)
        * ``applied_rules`` – list of rule names applied by the optimizer
        * ``rule_ids_applied`` – stable rewrite-rule identifiers
        * ``original_logical_plan`` / ``optimized_logical_plan`` – stable
          rendered plans when explanation was requested during execution
        * ``optimization_trace`` – structured rewrite events

        Example
        -------
        >>> result = Q.nodes().compute("degree").execute(net)
        >>> plan = result.explain_plan()
        >>> print(plan["applied_rules"])
        """
        optimizer_meta = self.meta.get("optimizer", {})
        self.meta.get("provenance", {})

        # Physical plan dict (stored by executor when optimizer is enabled)
        physical_plan = self.meta.get("physical_plan", None)

        plan: dict = {
            "logical_plan": self.meta.get("logical_plan_summary", "N/A"),
            "physical_plan": physical_plan,
            "estimated_cost": optimizer_meta.get("cost_after",
                              optimizer_meta.get("cost_before", None)),
            "actual_cost": optimizer_meta.get("actual_cost", None) if analyze else None,
            "applied_rules": optimizer_meta.get("rules_applied", []),
            "rule_ids_applied": optimizer_meta.get("rule_ids_applied", []),
            "original_logical_plan": optimizer_meta.get("original_logical_plan"),
            "optimized_logical_plan": optimizer_meta.get("optimized_logical_plan"),
            "optimization_trace": optimizer_meta.get(
                "optimization_trace", self.meta.get("optimizer_trace", {})
            ),
            "optimizer_enabled": optimizer_meta.get("enabled", False),
            "estimated_rows": optimizer_meta.get("estimated_rows", len(self.items)),
            "actual_rows": len(self.items),
            "plan_hash": optimizer_meta.get("plan_hash", None),
        }
        return plan

    def __or__(self, other: "QueryResult") -> "QueryResult":
        """Union operator: r1 | r2
        
        Combines two results, keeping items that appear in either result.
        This is post-compute algebra (operating on executed results with attributes).
        
        Args:
            other: Another QueryResult instance
            
        Returns:
            New QueryResult with union of items
            
        Raises:
            IncompatibleQueryError: If results have different targets
            AmbiguousIdentityError: If identity strategy is ambiguous
            AttributeConflictError: If attribute conflicts exist
            
        Example:
            >>> result1 = Q.nodes().from_layers(L["social"]).execute(net)
            >>> result2 = Q.nodes().from_layers(L["work"]).execute(net)
            >>> combined = result1 | result2
        """
        from .algebra import (
            check_result_compatibility,
            detect_identity_ambiguity,
            extract_item_identity,
            detect_attribute_conflicts,
            resolve_attribute_conflict,
            merge_uncertainty_info,
            AlgebraConfig,
            AmbiguousIdentityError,
        )

        check_result_compatibility(self, other)

        # Get or infer identity strategy
        config = AlgebraConfig()
        if 'identity_strategy' in self.meta:
            config.identity_strategy = self.meta['identity_strategy']
        elif 'identity_strategy' in other.meta:
            config.identity_strategy = other.meta['identity_strategy']
        elif detect_identity_ambiguity(self, other):
            raise AmbiguousIdentityError(
                "Identity strategy is ambiguous for multilayer results. "
                "Specify explicitly: result.resolve(identity='by_id') or result.resolve(identity='by_replica')"
            )

        # Get conflict resolution strategy
        if 'conflict_resolution' in self.meta:
            config.conflict_resolution = self.meta['conflict_resolution']
        elif 'conflict_resolution' in other.meta:
            config.conflict_resolution = other.meta['conflict_resolution']

        # Build identity map
        id_to_item1 = {extract_item_identity(item, config.identity_strategy): item for item in self.items}
        id_to_item2 = {extract_item_identity(item, config.identity_strategy): item for item in other.items}

        # Union of identities
        all_ids = set(id_to_item1.keys()) | set(id_to_item2.keys())
        shared_ids = set(id_to_item1.keys()) & set(id_to_item2.keys())

        # Merge items (prefer full item from first result for shared IDs)
        result_items = []
        for item_id in all_ids:
            if item_id in id_to_item1:
                result_items.append(id_to_item1[item_id])
            else:
                result_items.append(id_to_item2[item_id])

        # Merge attributes
        result_attributes = {}

        # Detect conflicts
        conflicts = detect_attribute_conflicts(self.attributes, other.attributes, shared_ids)

        # Merge each attribute
        for attr in set(self.attributes.keys()) | set(other.attributes.keys()):
            values1 = self.attributes.get(attr, {})
            values2 = other.attributes.get(attr, {})

            merged_values = {}
            for item_id in all_ids:
                item1 = id_to_item1.get(item_id)
                item2 = id_to_item2.get(item_id)

                val1 = (
                    values1.get(item1)
                    if isinstance(values1, dict) and item_id in id_to_item1 else None
                )
                val2 = (
                    values2.get(item2)
                    if isinstance(values2, dict) and item_id in id_to_item2 else None
                )

                if val1 is not None and val2 is not None:
                    # Both have value - resolve conflict
                    if attr in conflicts or val1 != val2:
                        merged_val = resolve_attribute_conflict(attr, val1, val2, config.conflict_resolution)
                    else:
                        merged_val = val1  # No conflict, use first
                elif val1 is not None:
                    merged_val = val1
                elif val2 is not None:
                    merged_val = val2
                else:
                    continue

                # Use the actual item from result_items
                actual_item = (
                    id_to_item1[item_id] if item_id in id_to_item1 else id_to_item2[item_id]
                )
                merged_values[actual_item] = merged_val

            result_attributes[attr] = merged_values

        # Merge metadata
        result_meta = {
            'algebra_operation': 'union',
            'operand_counts': [len(self.items), len(other.items)],
            'result_count': len(result_items),
            'identity_strategy': config.identity_strategy.value if hasattr(config.identity_strategy, 'value') else config.identity_strategy,
            'conflict_resolution': config.conflict_resolution.value if hasattr(config.conflict_resolution, 'value') else config.conflict_resolution,
        }

        # Merge uncertainty info
        uq1 = self.meta.get('uncertainty')
        uq2 = other.meta.get('uncertainty')
        merged_uq = merge_uncertainty_info(uq1, uq2)
        if merged_uq:
            result_meta['uncertainty'] = merged_uq

        return QueryResult(
            target=self.target,
            items=result_items,
            attributes=result_attributes,
            meta=result_meta,
            computed_metrics=self.computed_metrics | other.computed_metrics
        )

    def __and__(self, other: "QueryResult") -> "QueryResult":
        """Intersection operator: r1 & r2
        
        Combines two results, keeping only items that appear in both results.
        
        Args:
            other: Another QueryResult instance
            
        Returns:
            New QueryResult with intersection of items
            
        Example:
            >>> high_degree = Q.nodes().where(degree__gt=5).execute(net)
            >>> high_betweenness = Q.nodes().where(betweenness__gt=0.1).execute(net)
            >>> hubs = high_degree & high_betweenness
        """
        from .algebra import (
            check_result_compatibility,
            detect_identity_ambiguity,
            extract_item_identity,
            detect_attribute_conflicts,
            resolve_attribute_conflict,
            merge_uncertainty_info,
            AlgebraConfig,
            AmbiguousIdentityError,
        )

        check_result_compatibility(self, other)

        # Get or infer identity strategy
        config = AlgebraConfig()
        if 'identity_strategy' in self.meta:
            config.identity_strategy = self.meta['identity_strategy']
        elif 'identity_strategy' in other.meta:
            config.identity_strategy = other.meta['identity_strategy']
        elif detect_identity_ambiguity(self, other):
            raise AmbiguousIdentityError(
                "Identity strategy is ambiguous for multilayer results. "
                "Specify explicitly: result.resolve(identity='by_id') or result.resolve(identity='by_replica')"
            )

        # Get conflict resolution strategy
        if 'conflict_resolution' in self.meta:
            config.conflict_resolution = self.meta['conflict_resolution']
        elif 'conflict_resolution' in other.meta:
            config.conflict_resolution = other.meta['conflict_resolution']

        # Build identity map
        id_to_item1 = {extract_item_identity(item, config.identity_strategy): item for item in self.items}
        id_to_item2 = {extract_item_identity(item, config.identity_strategy): item for item in other.items}

        # Intersection of identities
        shared_ids = set(id_to_item1.keys()) & set(id_to_item2.keys())

        # Keep items from first result
        result_items = [id_to_item1[item_id] for item_id in shared_ids]

        # Merge attributes (only for shared items)
        result_attributes = {}
        conflicts = detect_attribute_conflicts(self.attributes, other.attributes, shared_ids)

        for attr in set(self.attributes.keys()) | set(other.attributes.keys()):
            values1 = self.attributes.get(attr, {})
            values2 = other.attributes.get(attr, {})

            merged_values = {}
            for item_id in shared_ids:
                item = id_to_item1[item_id]

                val1 = values1.get(item) if isinstance(values1, dict) else None
                val2 = values2.get(id_to_item2[item_id]) if isinstance(values2, dict) else None

                if val1 is not None and val2 is not None:
                    if attr in conflicts or val1 != val2:
                        merged_val = resolve_attribute_conflict(attr, val1, val2, config.conflict_resolution)
                    else:
                        merged_val = val1
                elif val1 is not None:
                    merged_val = val1
                elif val2 is not None:
                    merged_val = val2
                else:
                    continue

                merged_values[item] = merged_val

            result_attributes[attr] = merged_values

        # Merge metadata
        result_meta = {
            'algebra_operation': 'intersection',
            'operand_counts': [len(self.items), len(other.items)],
            'result_count': len(result_items),
            'identity_strategy': config.identity_strategy.value if hasattr(config.identity_strategy, 'value') else config.identity_strategy,
        }

        # Merge uncertainty info
        merged_uq = merge_uncertainty_info(
            self.meta.get('uncertainty'),
            other.meta.get('uncertainty')
        )
        if merged_uq:
            result_meta['uncertainty'] = merged_uq

        return QueryResult(
            target=self.target,
            items=result_items,
            attributes=result_attributes,
            meta=result_meta,
            computed_metrics=self.computed_metrics | other.computed_metrics
        )

    def __sub__(self, other: "QueryResult") -> "QueryResult":
        """Difference operator: r1 - r2
        
        Keeps items from first result that are not in second result.
        
        Args:
            other: Another QueryResult instance
            
        Returns:
            New QueryResult with difference
            
        Example:
            >>> all_nodes = Q.nodes().execute(net)
            >>> outliers = Q.nodes().where(degree__gt=10).execute(net)
            >>> normal = all_nodes - outliers
        """
        from .algebra import (
            check_result_compatibility,
            detect_identity_ambiguity,
            extract_item_identity,
            AlgebraConfig,
            AmbiguousIdentityError,
        )

        check_result_compatibility(self, other)

        # Get identity strategy
        config = AlgebraConfig()
        if 'identity_strategy' in self.meta:
            config.identity_strategy = self.meta['identity_strategy']
        elif 'identity_strategy' in other.meta:
            config.identity_strategy = other.meta['identity_strategy']
        elif detect_identity_ambiguity(self, other):
            raise AmbiguousIdentityError(
                "Identity strategy is ambiguous for multilayer results. "
                "Specify explicitly: result.resolve(identity='by_id') or result.resolve(identity='by_replica')"
            )

        # Build identity sets
        ids1 = {extract_item_identity(item, config.identity_strategy) for item in self.items}
        ids2 = {extract_item_identity(item, config.identity_strategy) for item in other.items}

        # Difference
        diff_ids = ids1 - ids2

        # Keep items from first result that are in difference
        id_to_item1 = {extract_item_identity(item, config.identity_strategy): item for item in self.items}
        result_items = [id_to_item1[item_id] for item_id in diff_ids]

        # Keep only attributes for result items
        result_attributes = {}
        for attr, values in self.attributes.items():
            if isinstance(values, dict):
                result_attributes[attr] = {
                    item: values[item] 
                    for item in result_items 
                    if item in values
                }
            elif isinstance(values, list):
                values_by_item = dict(zip(self.items, values))
                result_attributes[attr] = [values_by_item.get(item) for item in result_items]
            else:
                result_attributes[attr] = values

        result_meta = {
            'algebra_operation': 'difference',
            'operand_counts': [len(self.items), len(other.items)],
            'result_count': len(result_items),
            'identity_strategy': config.identity_strategy.value if hasattr(config.identity_strategy, 'value') else config.identity_strategy,
        }

        return QueryResult(
            target=self.target,
            items=result_items,
            attributes=result_attributes,
            meta=result_meta,
            computed_metrics=self.computed_metrics.copy()
        )

    def __xor__(self, other: "QueryResult") -> "QueryResult":
        """Symmetric difference operator: r1 ^ r2
        
        Keeps items that appear in exactly one result (not both).
        
        Args:
            other: Another QueryResult instance
            
        Returns:
            New QueryResult with symmetric difference
            
        Example:
            >>> social = Q.nodes().from_layers(L["social"]).execute(net)
            >>> work = Q.nodes().from_layers(L["work"]).execute(net)
            >>> exclusive = social ^ work  # In one layer, not both
        """
        from .algebra import (
            check_result_compatibility,
            detect_identity_ambiguity,
            extract_item_identity,
            AlgebraConfig,
            AmbiguousIdentityError,
        )

        check_result_compatibility(self, other)

        # Get identity strategy
        config = AlgebraConfig()
        if 'identity_strategy' in self.meta:
            config.identity_strategy = self.meta['identity_strategy']
        elif 'identity_strategy' in other.meta:
            config.identity_strategy = other.meta['identity_strategy']
        elif detect_identity_ambiguity(self, other):
            raise AmbiguousIdentityError(
                "Identity strategy is ambiguous for multilayer results. "
                "Specify explicitly"
            )

        # Build identity maps
        id_to_item1 = {extract_item_identity(item, config.identity_strategy): item for item in self.items}
        id_to_item2 = {extract_item_identity(item, config.identity_strategy): item for item in other.items}

        # Symmetric difference
        ids1 = set(id_to_item1.keys())
        ids2 = set(id_to_item2.keys())
        sym_diff_ids = ids1 ^ ids2

        # Build result items
        result_items = []
        result_attributes = {}

        for item_id in sym_diff_ids:
            if item_id in id_to_item1:
                result_items.append(id_to_item1[item_id])
            else:
                result_items.append(id_to_item2[item_id])

        # Merge attributes from both sources
        for attr in set(self.attributes.keys()) | set(other.attributes.keys()):
            values1 = self.attributes.get(attr, {})
            values2 = other.attributes.get(attr, {})
            if isinstance(values1, list):
                values1 = dict(zip(self.items, values1))
            if isinstance(values2, list):
                values2 = dict(zip(other.items, values2))

            merged_values = {}
            for item in result_items:
                item_id = extract_item_identity(item, config.identity_strategy)

                if item_id in id_to_item1:
                    val = values1.get(item) if isinstance(values1, dict) else None
                else:
                    val = values2.get(item) if isinstance(values2, dict) else None

                if val is not None:
                    merged_values[item] = val

            result_attributes[attr] = merged_values

        result_meta = {
            'algebra_operation': 'symmetric_difference',
            'operand_counts': [len(self.items), len(other.items)],
            'result_count': len(result_items),
            'identity_strategy': config.identity_strategy.value if hasattr(config.identity_strategy, 'value') else config.identity_strategy,
        }

        return QueryResult(
            target=self.target,
            items=result_items,
            attributes=result_attributes,
            meta=result_meta,
            computed_metrics=self.computed_metrics | other.computed_metrics
        )
