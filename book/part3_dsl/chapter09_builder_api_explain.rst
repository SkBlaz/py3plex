Builder Plans: Inspect What Was Actually Generated
==================================================

``generate()`` in the companion creates a query with an intentionally
duplicated exact degree computation and requests ``explain_plan=True``.
It executes the same AST with optimization disabled and compares **items
and attribute values**, not just counts.

.. literalinclude:: ../../scripts/book_companion.py
   :language: python
   :start-at:     query = Q.nodes().compute("degree", "degree")
   :end-at:     plan = result.explain_plan()

Actual Build Output
-------------------

The output below is regenerated from ``result.explain_plan()``. Long
diagnostic dictionary lines are wrapped at source generation, without
truncating their contents; ``plan.json`` preserves the complete structure.

.. literalinclude:: ../_build/evidence/plan.txt
   :language: text

Read the tree from its scan upward: select metro result rows, expose the
degree computation, then limit the result to five rows.
R006 removes an exact duplicate deterministic computation signature.
The rewrite is safe here because degree has no uncertainty, approximation,
side effects or different parameters. It would not justify merging
independent stochastic computations or moving a limit across a sort.

The logical/physical plan is **diagnostic metadata**. The established DSL
executor still determines the output and aggregate-degree scope.
Do not read the filter's position in this tree as proof that degree was
computed on a survivor-induced graph. No optimizer speedup is claimed.
The equivalence check guards the actual result, not an assumed execution
order.

Readable Chains Without Clipping
--------------------------------

The source listings use parenthesized expressions or short named stages.
There is no long, single-line "opaque chain" whose right side can disappear
in the PDF. Query builders are mutable; save an AST copy if a baseline must
remain separate from later mutations.

A plan can help diagnose a missing layer or uncomputed field, but it cannot
validate a scientific claim. The scope tests and independently defined
graphs in the preceding chapter supply that validation.
