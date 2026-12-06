.. _visualization-chapter:

Visualization: Diagnose State and Layout Separately
===================================================

``figures()`` in ``scripts/book_companion.py`` constructs both figures from
the canonical network with Matplotlib's headless backend. The full function
is in the companion source; tests verify the input graph is unchanged.

.. figure:: ../_build/evidence/representations.png
   :width: 100%

   Same station population, two representations. Left: color is mode, labels
   are physical station IDs, solid lines are routes and faint dashed lines
   are three-minute identity transfers. Equal node sizes encode no score.
   Right: union of physical endpoint pairs, repeated routes collapsed and
   transfer state omitted; circular placement has no geographical meaning.
   The question is what the projection discards, not which picture is nicer.

The left grid makes the bus isolates and identity continuity inspectable.
The right panel cannot distinguish mode changes from continuous travel.
Neither plot contains a measured flow or demand.

.. figure:: ../_build/evidence/layouts.png
   :width: 100%

   Identical projected topology in two spring layouts, seeds 7 and 42,
   unweighted layout forces. Arrows identify C in each panel. Apparent
   distances and separation change, but C's neighbors do not. This is a
   layout diagnostic, not evidence of a changed bridge.

The structural follow-up is an explicit removal test. C has four distinct
neighbors in the projection, but removing it leaves A--B--D--E connected;
it is not an articulation point. The companion tests this independently of
layout. A genuine cross-layer brokerage diagnosis instead uses the
transportation chapter's weighted, cross-mode endpoint statistic.
Within-layer betweenness followed by coverage would establish only repeated
prominence and cannot confirm a visual transfer-broker story.
