Failures and Scientific Interpretation
======================================

The companion treats failed computations as build failures, not missing
values to replace with zero. A successful run is necessary for reproducing a
table; it does not establish the validity of a scientific interpretation.

For a DSL workflow, catch ``py3plex.dsl.errors.DslError`` and preserve its
diagnostic. Its subclasses include ``UnknownLayerError``,
``UnknownMeasureError``, ``DslSyntaxError`` and ``DslExecutionError``.
For library file operations, catch ``py3plex.exceptions.Py3plexIOError``.
Backend calls can raise their own exceptions: NetworkX PageRank raises
``networkx.PowerIterationFailedConvergence`` when its iteration limit is
exhausted. Record that failure and review the tolerance and iteration limit;
do not publish the preceding iterate as a converged score.

These are different from a **scope error**: a query can execute successfully
while computing on the wrong graph. The deliberately incorrect expectation
in the testing chapter demonstrates why scientific-answer assertions are
needed in addition to exception handling.
