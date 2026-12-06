Design: Describe Transformations, Not Backend Labels
====================================================

py3plex supplies NetworkX-compatible replica graphs and compositional query
interfaces [Skrlj2019a]_. An external graph algorithm does **not** flatten
those graphs merely because it is delegated. NetworkX shortest paths on a
replica graph retain its replica vertices and transfer edges.

Four Different Operations
-------------------------

**Layer restriction** induces a graph on selected layers. Edges survive only
when both endpoints belong to the induced vertex set.

**Supra-graph computation** uses replicas as states and includes admissible
interlayer edges. A standard algorithm can operate on this state space.

**Physical projection** merges replica identities and combines domain edges
by a declared rule, removing transfer state and usually its costs.

**Output aggregation** combines already-computed replica scores. It does not
retroactively compute the metric on a projected graph.

These operations can be composed, but they are not interchangeable.
Grouping result rows is a fifth, non-topological operation.
The semantic contract later in the book tests the distinctions against the
checked-out executor rather than relying on method names.

Independent Method Dimensions
-----------------------------

Input transformation, algorithm, approximation and randomness are separate
dimensions. A computation can use a supra graph, a delegated NetworkX
algorithm and seeded source sampling simultaneously.
The method specifications in the algorithms chapter expose all four.
Additional packages and exact source links are consolidated in Appendix E;
their existence is not evidence for any analysis in this book.
