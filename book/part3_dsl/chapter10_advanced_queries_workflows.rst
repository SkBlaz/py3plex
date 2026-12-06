.. _advanced-dsl-chapter:

Coverage, Entity Ranking and Measured Approximation
===================================================

Coverage Is Selection, Not Aggregation
--------------------------------------

The fixture below has three people and three layers. B has no replica in
``three``; B and C tie at score two in ``one``.
``coverage_example()`` registers the supplied score as ``book_score`` and
executes the real DSL's top-two grouping and coverage modes.
Scores here are deliberately supplied numbers, not centrality estimates.

.. include:: ../_build/evidence/coverage_input.txt

.. include:: ../_build/evidence/coverage.txt

In this implementation, the truncated descending top-k keeps C rather than
B at the tied cutoff in ``one``. It uses the lexicographically larger
replica identifier there, then orders retained equal-score rows by ascending
ID. This is a deterministic selection policy, not a substantive difference
in score. The independent case-study helper instead declares an ascending-ID
cutoff policy; its behavior must not be inferred from the DSL.

Coverage compares physical IDs, but returns **selected replicas**, not one
row per person. Passing coverage does not restore replicas excluded by
top-k. ``any`` keeps the union; ``all`` requires all formed groups;
``at_least(k=2)`` requires two; ``fraction(p=2/3)`` requires
:math:`\lceil p\,g\rceil=2` of g=3 groups.
Absent replicas do not count as hits.

The denominator is the number of groups formed from rows entering grouping,
before top-k and coverage. A formed group emptied by top-k still counts;
a requested layer with **no entering rows** creates no group and does not
count. An empty network has no groups and returns no items.
Tests exercise both empty-group and absent-group cases.
This denominator is not necessarily the number of declared network layers.

From Replica Rows to a Ranked Person Table
------------------------------------------

We choose a separate entity statistic: sum the original supplied scores
over the three declared layers, with missing replicas zero. Order by
decreasing sum, then ascending person ID. This is not a coverage count
or a sum over selected rows alone.

.. literalinclude:: ../../scripts/book_companion.py
   :pyobject: entity_scores
   :language: python

.. include:: ../_build/evidence/entity_order.txt

Coverage eligibility and this ordering must be composed explicitly if both
are desired. The social chapter does so and prints layer-hit counts alongside
the aggregate score.

One Measured Approximation Trade-off
------------------------------------

``measured_betweenness()`` runs exact Brandes and NetworkX's k=32 source
sampled estimator on the **same** seeded Barabasi--Albert graph:
250 vertices, 741 edges, seed 42, no layers, unit edge costs.
The use of one simple graph isolates approximation, not representation.

.. include:: ../_build/evidence/performance.txt

.. include:: ../_build/evidence/performance_environment.txt

Each method is measured once with a monotonic wall clock and
``tracemalloc`` peak Python allocation. This is not process RSS or native
allocation accounting. The top-ten overlap uses the same ascending-ID
tie break. Runtime and memory are environment-specific observations, not
a speed guarantee; the full maximum absolute score error is recorded too.
The build's Python, platform, machine, CPU count and package versions are
in ``manifest.json``. On CI, ``environment.txt`` additionally records the
CPU model and TeX versions; the archive links the table to that hardware.

.. literalinclude:: ../../scripts/book_companion.py
   :pyobject: measured_betweenness
   :language: python

A quicker result with less-than-perfect top-ten overlap has an analytical
price. Use this measurement to choose a screening tolerance, not to claim
small score gaps are exact. No claim about optimizer runtime follows from
this source-sampling experiment.

Uncertainty of the Whole Selection
----------------------------------

The social case reruns independent layer computation, top-k, coverage and
entity ranking in every edge-bootstrap replicate. It reports both ranks and
final-set membership. That distinction matters: a confidence interval for a
single metric does not describe whether an item survives the full selection
procedure. Additional temporal, semiring, embedding and pooling APIs remain
in the versioned navigation appendix rather than adding unworked methods here.

.. _limitations-stability-chapter:

Interpretation Boundary
-----------------------

The following case studies establish results for specified synthetic graphs,
not empirical influence, biological mechanisms or transport forecasts.
Their controlled comparisons, complete replicate procedures and service
calculations replace the earlier edition's unsupported numerical findings.
