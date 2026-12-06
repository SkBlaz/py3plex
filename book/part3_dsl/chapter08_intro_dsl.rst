.. _dsl-chapter:

DSL Semantics: Computation Graph Is Not the Result Table
========================================================

The statements below describe the checked-out py3plex 2.0.94 implementation
used by this companion. Source behavior is tested in
``tests/test_book_companion.py``. Theory references do not establish
implementation behavior; ``manifest.json`` identifies the source commit.
Other executable query examples are in ``examples/dsl_zoo/``.

Semantic Contract for Node Queries
----------------------------------

.. list-table::
   :header-rows: 1

   * - Pattern
     - Computation graph
     - Returned units
   * - compute betweenness, no scope
     - Full replica graph, including couplings
     - Replica scores
   * - from_layers metro, compute betweenness
     - Graph induced by all metro replicas
     - Metro replicas
   * - where layer metro, compute betweenness
     - Full graph; WHERE selects rows only
     - Metro replicas, full-graph scores
   * - compute betweenness, per_layer
     - Full graph; grouping changes no topology
     - Replica rows grouped by layer
   * - from_layers metro, compute degree
     - Full graph: aggregate-degree exception
     - Metro replicas with total degree
   * - from_layers metro, compute degree kind intra
     - Metro-induced graph
     - Metro replicas with within-mode degree

Betweenness in these DSL calls is exact, unweighted and endpoint-excluding,
normalized by the computation graph's vertex count. The built-in registered
metric does not use ``cost_min``. WHERE and LIMIT do not induce the metric
graph from surviving rows. To compute on a survivor-induced graph, explicitly
construct that graph and run the metric there.
``end_grouping()`` is a readability marker, not a layer-recomputation step.
The degree ``kind="intra"`` example is restricted to a **single** layer;
do not generalize it to exclusion of all interlayer edges in a multi-layer
selection.

Small Graph, Different Answers
------------------------------

These numbers use the same commuter fixture. The full computation has
15 replicas; the metro-induced computation has five:

.. include:: ../_build/evidence/scope.txt

For the metro path, B lies on three of the six admissible non-B pairs,
giving 0.5. C lies on four, giving 2/3. The full graph includes bus
shortcuts and transfers and a different denominator.
Grouping cannot turn the full-graph answer into those metro answers.

The query-construction portion below shows the separate scopes. The full
``scope_demo()`` function checks each result independently with NetworkX
and is exercised by the companion tests.

.. literalinclude:: ../../scripts/book_companion.py
   :pyobject: scope_demo
   :end-before:     metric = "betweenness_centrality"
   :language: python

Builder Order and Mutability
----------------------------

The builder is lazy and mutable. Splitting a chain into names can improve
readability, but those names can refer to the same builder object; they are
not automatically immutable intermediate queries.
Method order or indentation is not proof of graph scope.
Use ``to_ast()`` to capture a copy and inspect generated execution metadata.
The next chapter prints an actual plan and distinguishes its diagnostic
rewrites from executor behavior.
