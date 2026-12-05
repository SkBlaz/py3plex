"""GraphProgram - Immutable, typed, compositional program objects for py3plex DSL.

This module implements GraphProgram as a first-class program representation with:
- Immutable design (all transformations return new instances)
- Stable hashing for reproducibility
- Type signatures from the type system
- Program composition with type checking
- Metadata tracking for provenance
- Integration with existing DSL executor

Example:
    >>> from py3plex.dsl import Q
    >>> from py3plex.dsl.program import GraphProgram
    >>>
    >>> # Create program from AST
    >>> ast = Q.nodes().compute("degree").order_by("degree").to_ast()
    >>> program = GraphProgram.from_ast(ast)
    >>>
    >>> # Execute on network
    >>> result = program.execute(network)
    >>>
    >>> # Compose programs
    >>> program2 = GraphProgram.from_ast(Q.nodes().compute("betweenness").to_ast())
    >>> composed = program.compose(program2)
"""

from __future__ import annotations

import copy
import hashlib
import json
import time
from pathlib import Path
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

from ..ast import Query, SelectStmt, Target, ast_from_json, ast_to_json
from ..executor import execute_ast
from ..result import QueryResult
from .types import Type, infer_type, type_check, TypeCheckError

# Import library version
try:
    from py3plex import __version__ as LIBRARY_VERSION
except ImportError:
    LIBRARY_VERSION = "unknown"


DSL_VERSION = "2.0"


@dataclass(frozen=True)
class ProgramMetadata:
    """Metadata for a GraphProgram.
    
    Tracks creation time, versions, and provenance for reproducibility.
    
    Attributes:
        creation_timestamp: Unix timestamp when program was created
        dsl_version: DSL version used to create the program
        library_version: py3plex version used to create the program
        cost_model_hints: Optional hints for cost estimation
        randomness_metadata: Optional metadata about random seeds/reproducibility
        provenance_chain: List of transformations applied to create this program
    
    Example:
        >>> meta = ProgramMetadata(
        ...     creation_timestamp=time.time(),
        ...     dsl_version="2.0",
        ...     library_version="1.1.2",
        ...     provenance_chain=["from_ast", "optimize"]
        ... )
    """
    
    creation_timestamp: float
    dsl_version: str
    library_version: str
    cost_model_hints: Optional[Dict[str, Any]] = None
    randomness_metadata: Optional[Dict[str, Any]] = None
    provenance_chain: List[str] = field(default_factory=list)
    
    def to_dict(self) -> Dict[str, Any]:
        """Serialize to dictionary."""
        return {
            "creation_timestamp": self.creation_timestamp,
            "dsl_version": self.dsl_version,
            "library_version": self.library_version,
            "cost_model_hints": self.cost_model_hints,
            "randomness_metadata": self.randomness_metadata,
            "provenance_chain": list(self.provenance_chain),
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> ProgramMetadata:
        """Deserialize from dictionary."""
        return cls(
            creation_timestamp=data["creation_timestamp"],
            dsl_version=data["dsl_version"],
            library_version=data["library_version"],
            cost_model_hints=data.get("cost_model_hints"),
            randomness_metadata=data.get("randomness_metadata"),
            provenance_chain=data.get("provenance_chain", []),
        )


@dataclass(frozen=True)
class GraphProgram:
    """Immutable, typed, compositional graph program.
    
    A GraphProgram is a first-class representation of a DSL query that can be:
    - Type checked statically
    - Hashed for reproducibility
    - Composed with other programs
    - Optimized via rewrite rules
    - Serialized and cached
    
    All program transformations (compose, optimize) return new instances.
    
    Attributes:
        canonical_ast: Deep copy of the DSL AST (immutable)
        type_signature: Inferred type from the type system
        program_hash: Stable 64-char hex hash for reproducibility
        metadata: Program metadata with provenance
    
    Example:
        >>> from py3plex.dsl import Q
        >>> ast = Q.nodes().compute("degree").to_ast()
        >>> program = GraphProgram.from_ast(ast)
        >>> print(program.hash())
        >>> result = program.execute(network)
    """
    
    _canonical_ast: Query
    _type_signature: Type
    program_hash: str
    _metadata: ProgramMetadata

    @property
    def canonical_ast(self) -> Query:
        """Return an independent AST so callers cannot alter this program."""
        return copy.deepcopy(self._canonical_ast)

    @property
    def type_signature(self) -> Type:
        """Return an independent type signature."""
        return copy.deepcopy(self._type_signature)

    @property
    def metadata(self) -> ProgramMetadata:
        """Return independent provenance and cost metadata."""
        return copy.deepcopy(self._metadata)
    
    @classmethod
    def from_ast(
        cls,
        ast: Query,
        provenance: Optional[List[str]] = None,
        cost_hints: Optional[Dict[str, Any]] = None,
        randomness_meta: Optional[Dict[str, Any]] = None,
    ) -> GraphProgram:
        """Create a GraphProgram from a DSL AST.
        
        Args:
            ast: Query AST to wrap
            provenance: Optional provenance chain
            cost_hints: Optional cost model hints
            randomness_meta: Optional randomness metadata
        
        Returns:
            New GraphProgram instance
        
        Raises:
            TypeCheckError: If AST fails type checking
        
        Example:
            >>> from py3plex.dsl import Q
            >>> ast = Q.nodes().compute("degree").to_ast()
            >>> program = GraphProgram.from_ast(ast)
        """
        # Type check the AST
        type_check(ast)
        
        # Deep copy AST to ensure immutability
        canonical_ast = copy.deepcopy(ast)
        
        # Infer type signature
        type_signature = infer_type(canonical_ast)
        
        # Create metadata
        metadata = ProgramMetadata(
            creation_timestamp=time.time(),
            dsl_version=DSL_VERSION,
            library_version=LIBRARY_VERSION,
            cost_model_hints=copy.deepcopy(cost_hints),
            randomness_metadata=copy.deepcopy(randomness_meta),
            provenance_chain=copy.deepcopy(provenance) if provenance is not None else ["from_ast"],
        )
        
        # Compute stable hash
        program_hash = cls._compute_hash(canonical_ast, metadata)
        
        return cls(
            _canonical_ast=canonical_ast,
            _type_signature=type_signature,
            program_hash=program_hash,
            _metadata=metadata,
        )
    
    @staticmethod
    def _compute_hash(ast: Query, metadata: ProgramMetadata) -> str:
        """Compute stable hash for the program.
        
        Hash is stable across Python versions and independent of dict ordering.
        
        Args:
            ast: Canonical AST
            metadata: Program metadata
        
        Returns:
            64-character hex string (SHA-256 hash)
        """
        # Serialize AST to canonical JSON (sorted keys)
        ast_dict = _ast_to_dict(ast)
        ast_json = json.dumps(ast_dict, sort_keys=True, separators=(',', ':'))
        
        # Serialize relevant metadata (exclude timestamp for reproducibility)
        meta_dict = {
            "dsl_version": metadata.dsl_version,
            "library_version": metadata.library_version,
        }
        meta_json = json.dumps(meta_dict, sort_keys=True, separators=(',', ':'))
        
        # Combine and hash
        combined = f"{ast_json}|{meta_json}"
        return hashlib.sha256(combined.encode('utf-8')).hexdigest()
    
    def hash(self) -> str:
        """Return the stable program hash.
        
        Returns:
            64-character hex string
        
        Example:
            >>> program.hash()
            'a3b5c7d9...'
        """
        return self.program_hash
    
    def execute(
        self,
        network: Any,
        params: Optional[Dict[str, Any]] = None,
        progress: bool = True,
        explain_plan: bool = False,
        seed: Optional[int] = None,
        n_jobs: int = 1,
        cache_policy: str = "auto",
        planner_config: Optional[Dict[str, Any]] = None,
        optimize: Optional[bool] = None,
        **kwargs: Any,
    ) -> QueryResult:
        """Execute the program on a network.
        
        Args:
            network: Multilayer network object
            params: Parameter bindings for the query
            progress: If True, log progress messages
            explain_plan: If True, populate result.meta["plan"]
            seed: Random seed for reproducibility
            n_jobs: Number of parallel jobs for execution
            cache_policy: Cache policy ("auto", "enabled", "disabled")
            optimize: Override the configured DSL optimizer setting
            **kwargs: Additional execution parameters
        
        Returns:
            QueryResult from DSL executor
        
        Example:
            >>> result = program.execute(network, params={"k": 10}, seed=42)
            >>> df = result.to_pandas()
        """
        # Set random seed if provided
        if seed is not None:
            import random
            import numpy as np
            random.seed(seed)
            np.random.seed(seed)
        
        if optimize is None:
            from py3plex import config
            optimize = bool(getattr(config, "OPTIMIZER_ENABLED", False))

        # Cache only seeded executions. Unsupported values execute normally
        # without caching rather than receiving an incomplete cache identity.
        cache_key = None
        use_cache = seed is not None and cache_policy != "disabled"
        if use_cache and cache_policy == "auto":
            # Filtering, aliases and ordering do not make degree expensive
            # enough to justify a content hash. Explicit caching remains safe
            # for direct graph/attribute edits because it hashes all content.
            select = self.canonical_ast.select
            cheap_degree = (
                select is not None
                and select.target == Target.NODES
                and bool(select.compute)
                and all(item.name == "degree" and not item.uncertainty
                        and not item.approx for item in select.compute)
                and select.uq_config is None
                and select.auto_community_config is None
                and select.sensitivity_spec is None
                and select.embedding_spec is None
            )
            use_cache = not cheap_degree
        if use_cache:
            from .cache import (
                get_global_cache,
                graph_fingerprint,
                execution_fingerprint,
                _fingerprint_value,
                environment_signature,
                CacheKey,
            )
            cache = get_global_cache()
            
            try:
                execution_context = execution_fingerprint(
                    seed=seed,
                    n_jobs=n_jobs,
                    params=params,
                    planner_config=planner_config,
                    explain_plan=explain_plan,
                    optimize=optimize,
                )
                from ..layers import LayerSet

                groups = LayerSet.list_groups()
                if groups:
                    group_definitions = {name: asdict(group.expr) for name, group in groups.items()}
                    execution_context = _fingerprint_value((execution_context, group_definitions))
                graph_identity = graph_fingerprint(network)
            except (TypeError, ValueError):
                pass
            else:
                cache_key = CacheKey(
                    graph_fingerprint=graph_identity,
                    program_hash=self.program_hash,
                    execution_context=execution_context,
                    environment_signature=environment_signature(),
                )
            
            # Try to get from cache
            if cache_key is not None:
                cached_result = cache.get(cache_key)
                if cached_result is not None:
                    return cached_result
        
        # Execute the query
        result = execute_ast(
            network=network,
            query=self.canonical_ast,
            params=params,
            progress=progress,
            explain_plan=explain_plan,
            planner_config=planner_config,
            optimize=optimize,
        )
        
        # Store in cache if enabled
        if cache_key is not None:
            cache.put(cache_key, result)
        
        return result
    
    def compose(self, other: GraphProgram) -> GraphProgram:
        """Combine compatible metric computations into one program.
        
        Both programs must select the same target and contain only compute
        operations. Other query stages cannot be represented by the merged
        SelectStmt without changing their order or meaning.
        
        Args:
            other: Program to compose with
        
        Returns:
            New composed GraphProgram
        
        Raises:
            TypeCheckError: If output/input types don't match
        
        Example:
            >>> p1 = GraphProgram.from_ast(Q.nodes().compute("degree").to_ast())
            >>> p2 = GraphProgram.from_ast(Q.nodes().compute("betweenness").to_ast())
            >>> composed = p1.compose(p2)
        """
        merged_ast = _merge_asts(self.canonical_ast, other.canonical_ast)
        
        # Merge provenance
        merged_provenance = (
            list(self.metadata.provenance_chain) + 
            ["compose"] + 
            list(other.metadata.provenance_chain)
        )
        
        # Create new program
        return GraphProgram.from_ast(
            merged_ast,
            provenance=merged_provenance,
        )
    
    def optimize(
        self,
        rules=None,
        context=None,
        fixpoint=True,
        budget=None,
        objective=None,
        **kwargs
    ) -> GraphProgram:
        """Optimize the program via rewrite rules with optional cost-based optimization.
        
        Applies correctness-preserving rewrite rules to optimize the program
        without changing semantics. Can also use cost-based optimization with budget.
        
        Args:
            rules: List of rewrite rules (defaults to standard rules)
            context: RewriteContext with network statistics
            fixpoint: If True, iterate until no more rules apply
            budget: Optional time budget (float seconds or string like "30s")
            objective: Optional CostObjective for multi-objective optimization
            **kwargs: Additional optimization configuration
        
        Returns:
            Optimized GraphProgram
        
        Example:
            >>> optimized = program.optimize()
            >>> optimized = program.optimize(rules=get_conservative_rules())
            >>> optimized = program.optimize(budget="30s", objective=CostObjective.MIN_TIME)
        """
        from .rewrite import apply_rewrites
        
        # If budget is specified, use cost-based optimization
        if budget is not None or objective is not None:
            from .rewrite import RewriteContext
            
            # Create or update context with objective
            if context is None:
                context = RewriteContext()
            
            if objective is not None:
                # Store objective in context for cost-aware rewrite decisions
                context = RewriteContext(
                    safety_mode=context.safety_mode,
                    preserve_order=context.preserve_order,
                    network_stats=context.network_stats,
                    metadata={**context.metadata, "cost_objective": objective},
                )
        
        return apply_rewrites(self, rules=rules, context=context, fixpoint=fixpoint)
    
    def explain(self, network: Optional[Any] = None) -> str:
        """Generate human-readable explanation of the program.

        Includes compiler-level information: resolved target, layers, logical
        plan steps, compute metrics with cost hints, and provenance hashes.

        Args:
            network: Optional network; used for layer resolution and cost hints.

        Returns:
            Multi-line string explaining what the program does.

        Example:
            >>> print(program.explain())
            Query target: nodes
            Layers: social, work
            Logical plan:
              1. ScanNodes
              2. LayerFilter
              3. PredicateFilter: degree > 5
              4. ComputeMetric: betweenness_centrality
            Warnings:
              - betweenness_centrality can be expensive on large graphs
            Provenance:
              ast_hash: a3b5c7d9...
        """
        # --- Header -----------------------------------------------------------
        target_val = str(self.canonical_ast.select.target.value)
        lines = [
            f"SELECT {target_val}",           # SQL-like summary line (backward compat)
            f"Query target: {target_val}",    # compiler-style target line
        ]

        select = self.canonical_ast.select

        # --- Layers -----------------------------------------------------------
        if select.layer_expr:
            try:
                layer_names = select.layer_expr.get_layer_names()
                lines.append(f"Layers: {', '.join(layer_names)}")
            except Exception:
                lines.append(f"Layers: {select.layer_expr}")
        elif select.layer_set:
            lines.append(f"Layers: {select.layer_set.explain()}")
            if network is not None:
                resolved = select.layer_set.resolve(network, warn_empty=False)
                lines.append("Resolved layers: " + ", ".join(
                    str(layer) for layer in sorted(resolved, key=repr)
                ))

        # --- Compute metrics --------------------------------------------------
        if select.compute:
            metric_names = [c.result_name for c in select.compute]
            lines.append(f"Compute metrics: {', '.join(metric_names)}")

        # --- Filter -----------------------------------------------------------
        if select.where:
            lines.append(f"Filter: {_format_condition(select.where)}")

        # --- Order / Limit ----------------------------------------------------
        if select.order_by:
            order_strs = [
                f"{o.key} {'DESC' if o.desc else 'ASC'}"
                for o in select.order_by
            ]
            lines.append(f"Order by: {', '.join(order_strs)}")
        if select.limit:
            lines.append(f"Limit: {select.limit}")

        # --- Logical plan -----------------------------------------------------
        logical_steps: List[str] = []
        if target_val == "nodes":
            logical_steps.append("ScanNodes")
        elif target_val == "edges":
            logical_steps.append("ScanEdges")
        else:
            logical_steps.append(f"Scan({target_val})")

        if select.layer_expr or select.layer_set:
            logical_steps.append("LayerFilter")

        if select.where:
            logical_steps.append(f"PredicateFilter: {_format_condition(select.where)}")

        if select.compute:
            for c in select.compute:
                logical_steps.append(f"ComputeMetric: {c.result_name}")

        if select.group_by:
            logical_steps.append("GroupByLayer")

        if select.order_by:
            order_strs = [f"{o.key} {'DESC' if o.desc else 'ASC'}" for o in select.order_by]
            logical_steps.append(f"OrderBy: {', '.join(order_strs)}")

        if select.limit:
            logical_steps.append(f"Limit: {select.limit}")

        if logical_steps:
            lines.append("Logical plan:")
            for i, step in enumerate(logical_steps, 1):
                lines.append(f"  {i}. {step}")

        # --- Warnings (cost hints) --------------------------------------------
        _EXPENSIVE = {"betweenness_centrality", "closeness_centrality", "eigenvector_centrality"}
        warnings: List[str] = []
        if select.compute:
            for c in select.compute:
                if c.result_name in _EXPENSIVE:
                    warnings.append(
                        f"{c.result_name} can be expensive on large graphs"
                    )
        if warnings:
            lines.append("Warnings:")
            for w in warnings:
                lines.append(f"  - {w}")

        # --- Planner plan (if available) --------------------------------------
        if network is not None:
            try:
                from ..planner import plan_query
                planned = plan_query(self.canonical_ast, network=network, params=None, config=None)
                lines.append(f"Plan hash: {planned.plan_hash}")
            except Exception:
                pass

        # --- Provenance / hash ------------------------------------------------
        lines.append("Provenance:")
        hash_val = self.program_hash[:16]
        lines.append(f"  Hash: {hash_val}...")        # backward compat key
        lines.append(f"  ast_hash: {hash_val}...")
        lines.append(f"  output type: {self.type_signature}")

        # --- Extra lint diagnostics when network is available -----------------
        if network is not None:
            try:
                from ..lint import explain as lint_explain
                explained = lint_explain(self.canonical_ast, graph=network)
                if explained.cost_estimate:
                    lines.append(f"Static cost estimate: {explained.cost_estimate}")
                if explained.diagnostics:
                    lines.append(f"Diagnostics: {len(explained.diagnostics)} issue(s)")
            except Exception:
                pass

        return "\n".join(lines)

    def lint(
        self,
        network: Optional[Any] = None,
        schema: Optional[Any] = None,
    ) -> List[Any]:
        """Run DSL lint checks for this program's AST."""
        from ..lint import lint as lint_query

        return lint_query(self.canonical_ast, graph=network, schema=schema)

    def check(self, network: Optional[Any] = None) -> None:
        """Perform semantic validation of this program against *network*.

        Raises :class:`~py3plex.dsl.errors.DSLCompileError` if any error-level
        lint diagnostics are detected so that callers receive a clear domain
        error instead of a confusing runtime failure.

        Args:
            network: Optional network used to resolve layers and validate metric
                compatibility.  Can be *None* for static checks only.

        Raises:
            DSLCompileError: If any validation error is found.

        Example:
            >>> program = Q.nodes().compute("degree").compile()
            >>> program.check(net)  # raises if invalid
        """
        from ..errors import DSLCompileError

        diagnostics = self.lint(network=network)
        errors = [d for d in diagnostics if getattr(d, "severity", None) == "error"]
        if errors:
            messages = "; ".join(getattr(d, "message", str(d)) for d in errors)
            raise DSLCompileError(
                f"Program failed semantic check ({len(errors)} error(s)): {messages}"
            )

    def plan(self, network: Optional[Any] = None) -> Any:
        """Produce an inspectable logical/physical plan for this program.

        Uses the existing :func:`~py3plex.dsl.planner.plan_query` infrastructure
        to build a :class:`~py3plex.dsl.planner.PlannedQuery` that exposes
        the planned stage order, required measures, cost estimates, and
        rewrite summary.

        Args:
            network: Optional network used for layer resolution and cost hints.

        Returns:
            :class:`~py3plex.dsl.planner.PlannedQuery`.

        Example:
            >>> plan = Q.nodes().compute("betweenness_centrality").compile().plan(net)
            >>> print(plan.plan_hash)
        """
        from ..planner import plan_query

        return plan_query(
            ast=self.canonical_ast,
            network=network,
            params=None,
            config=None,
        )

    def diff(self, other: GraphProgram) -> Dict[str, Any]:
        """Compute structural difference between two programs.
        
        Args:
            other: Program to compare with
        
        Returns:
            Dictionary describing differences
        
        Example:
            >>> diff = program1.diff(program2)
            >>> if diff['identical']:
            ...     print("Programs are identical")
        """
        # Basic structural diff - can be enhanced later
        diff_result = {
            "identical": self.program_hash == other.program_hash,
            "hash_self": self.program_hash,
            "hash_other": other.program_hash,
            "type_self": str(self.type_signature),
            "type_other": str(other.type_signature),
        }
        
        # Compare AST targets
        if self.canonical_ast.select.target != other.canonical_ast.select.target:
            diff_result["target_differs"] = {
                "self": self.canonical_ast.select.target.value,
                "other": other.canonical_ast.select.target.value,
            }
        
        # Compare compute items
        self_metrics = {c.result_name for c in self.canonical_ast.select.compute}
        other_metrics = {c.result_name for c in other.canonical_ast.select.compute}
        
        if self_metrics != other_metrics:
            diff_result["metrics_differ"] = {
                "only_in_self": list(self_metrics - other_metrics),
                "only_in_other": list(other_metrics - self_metrics),
            }
        
        return diff_result
    
    def to_dict(self) -> Dict[str, Any]:
        """Serialize program to dictionary.
        
        Returns:
            Dictionary representation suitable for JSON serialization
        
        Example:
            >>> program_dict = program.to_dict()
            >>> json.dumps(program_dict)
        """
        return {
            "canonical_ast": ast_to_json(self.canonical_ast, canonical=False),
            "type_signature": self.type_signature.to_dict(),
            "program_hash": self.program_hash,
            "metadata": self.metadata.to_dict(),
        }

    def save(self, path: str) -> None:
        """Save program to disk as JSON."""
        payload = {
            "schema_version": "1.0",
            "program_hash": self.program_hash,
            "ast_json": ast_to_json(self.canonical_ast, canonical=False),
            "metadata": self.metadata.to_dict(),
        }
        out_path = Path(path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> GraphProgram:
        """Deserialize program from dictionary.
        
        Args:
            data: Dictionary representation
        
        Returns:
            Reconstructed GraphProgram
        
        Raises:
            ValueError: If the AST is invalid or its stored hash does not match.
        
        Example:
            >>> program_dict = program.to_dict()
            >>> restored = GraphProgram.from_dict(program_dict)
            >>> assert restored.hash() == program.hash()
        """
        if not isinstance(data, dict):
            raise TypeError("GraphProgram data must be a dictionary")
        try:
            ast_data = data["canonical_ast"]
            metadata_data = data["metadata"]
        except KeyError as exc:
            raise ValueError(f"Missing GraphProgram field: {exc.args[0]}") from exc

        # Use the versioned AST codec as the single reconstruction path.
        if isinstance(ast_data, str):
            ast = ast_from_json(ast_data)
        else:
            raise ValueError(
                "Unsupported GraphProgram AST encoding; expected versioned AST JSON"
            )
        metadata = ProgramMetadata.from_dict(metadata_data)
        if isinstance(ast.select.target, str):
            ast.select.target = Target(ast.select.target)

        # Re-run type checking and inference rather than trusting serialized
        # derived state, then verify it agrees with the serialized signature.
        type_signature = infer_type(ast)
        serialized_type = data.get("type_signature")
        if serialized_type is not None and Type.from_dict(serialized_type) != type_signature:
            raise ValueError("Serialized GraphProgram type signature does not match its AST")

        program_hash = cls._compute_hash(ast, metadata)
        expected_hash = data.get("program_hash")
        if expected_hash is not None and expected_hash != program_hash:
            raise ValueError(
                "Serialized GraphProgram hash mismatch: "
                f"expected {expected_hash}, got {program_hash}"
            )

        return cls(
            _canonical_ast=copy.deepcopy(ast),
            _type_signature=type_signature,
            program_hash=program_hash,
            _metadata=metadata,
        )

    @classmethod
    def load(cls, path: str) -> GraphProgram:
        """Load program from disk saved via :meth:`save`."""
        in_path = Path(path)
        payload = json.loads(in_path.read_text(encoding="utf-8"))
        ast = ast_from_json(payload["ast_json"])
        if isinstance(ast.select.target, str):
            ast.select.target = Target(ast.select.target)

        loaded = cls.from_ast(
            ast,
            provenance=(payload.get("metadata") or {}).get("provenance_chain"),
            cost_hints=(payload.get("metadata") or {}).get("cost_model_hints"),
            randomness_meta=(payload.get("metadata") or {}).get("randomness_metadata"),
        )

        expected_hash = payload.get("program_hash")
        if expected_hash is not None and loaded.program_hash != expected_hash:
            raise ValueError(
                "Loaded GraphProgram hash mismatch: "
                f"expected {expected_hash}, got {loaded.program_hash}"
            )

        return loaded


def compose(p1: GraphProgram, p2: GraphProgram) -> GraphProgram:
    """Compose two programs sequentially.
    
    This is a convenience function equivalent to p1.compose(p2).
    
    Args:
        p1: First program
        p2: Second program
    
    Returns:
        Composed program
    
    Raises:
        TypeCheckError: If programs cannot be composed
    
    Example:
        >>> from py3plex.dsl.program import compose
        >>> composed = compose(program1, program2)
    """
    return p1.compose(p2)


# ============================================================================
# Helper Functions for AST Serialization
# ============================================================================


def _ast_to_dict(ast: Query) -> Dict[str, Any]:
    """Convert AST to dictionary with canonical ordering.
    
    Ensures deterministic serialization for stable hashing.
    """
    # Reuse the AST serializer so parameter references and every declared
    # SelectStmt field contribute to the hash. The former hand-written subset
    # omitted UQ, temporal, grouping, and other execution settings.
    return json.loads(ast_to_json(ast, canonical=False))


def _select_to_dict(select: SelectStmt) -> Dict[str, Any]:
    """Convert SelectStmt to dictionary."""
    result = {
        "target": select.target.value,
    }
    
    # Layer info
    if select.layer_expr:
        result["layer_expr"] = _layer_expr_to_dict(select.layer_expr)
    if select.layer_set:
        from ..layers import LayerSet as _LayerSet
        if isinstance(select.layer_set, _LayerSet):
            # LayerSet is an unevaluated expression AST – not iterable;
            # use its repr as a stable serialisable token.
            result["layer_set"] = repr(select.layer_set)
        else:
            result["layer_set"] = sorted(select.layer_set)
    
    # Compute items
    if select.compute:
        result["compute"] = [
            {
                "name": c.name,
                "alias": c.alias,
                "uncertainty": c.uncertainty,
            }
            for c in select.compute
        ]
    
    # Conditions
    if select.where:
        result["where"] = str(select.where)  # Simplified
    
    # Ordering
    if select.order_by:
        result["order_by"] = [
            {"key": o.key, "desc": o.desc}
            for o in select.order_by
        ]
    
    # Limit
    if select.limit:
        result["limit"] = select.limit
    
    # Grouping
    if select.group_by:
        result["group_by"] = sorted(select.group_by)
    
    return result


def _layer_expr_to_dict(layer_expr) -> Dict[str, Any]:
    """Convert LayerExpr to dictionary."""
    from ..ast import LayerExpr
    
    if isinstance(layer_expr, LayerExpr):
        return {
            "terms": [t.name for t in layer_expr.terms],
            "ops": layer_expr.ops,
        }
    return {}


def _merge_asts(ast1: Query, ast2: Query) -> Query:
    """Merge compute-only queries without dropping query stages."""
    select1 = ast1.select
    select2 = ast2.select
    
    # Verify targets match
    if select1.target != select2.target:
        raise TypeCheckError(
            f"Cannot compose queries with different targets: "
            f"{select1.target.value} vs {select2.target.value}",
            ast1
        )
    
    if ast1.explain or ast2.explain or ast1.dsl_version != ast2.dsl_version:
        raise TypeCheckError("Cannot compose EXPLAIN queries or different DSL versions", ast1)

    allowed = {"target", "compute", "autocompute"}
    declared = set(SelectStmt.__dataclass_fields__)
    for select in (select1, select2):
        default = SelectStmt(target=select.target)
        actual_fields = json.loads(ast_to_json(Query(explain=False, select=select), canonical=False))["select"]
        default_fields = json.loads(ast_to_json(Query(explain=False, select=default), canonical=False))["select"]
        unsupported = [name for name in declared - allowed if actual_fields[name] != default_fields[name]]
        unsupported.extend(set(vars(select)) - declared)
        if unsupported:
            raise TypeCheckError(
                f"Cannot compose a query containing {', '.join(sorted(unsupported))}; "
                "only metric computations can be combined",
                ast1,
            )
    if select1.autocompute != select2.autocompute:
        raise TypeCheckError("Cannot compose queries with different autocompute settings", ast1)

    merged_compute = copy.deepcopy(select1.compute)
    by_name = {item.name: item for item in merged_compute}
    for item in select2.compute:
        if item.name in by_name:
            if item != by_name[item.name]:
                raise TypeCheckError(f"Conflicting configurations for metric {item.name}", ast1)
        else:
            merged_compute.append(copy.deepcopy(item))
            by_name[item.name] = item

    merged_select = SelectStmt(target=select1.target, compute=merged_compute,
                               autocompute=select1.autocompute)
    return Query(
        explain=False,
        select=merged_select,
        dsl_version=ast1.dsl_version,
    )


def _format_condition(condition) -> str:
    """Format condition for human-readable output."""
    # Simplified - just convert to string
    return str(condition)
