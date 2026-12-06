Transportation: Costs, Capacity and a Defined Service Outcome
=============================================================

**Status: constructed synthetic scenario.** We reuse ``commuter_network()``,
not a city's transport data. These transportation resilience claims apply
only to the stated toy service model. The unsupported S04/S01 rank changes
in the earlier edition are withdrawn.

State Space and Units
---------------------

The same five stations have metro, bus and walk replicas, with three-minute
identity transfers between modes. There is no bike expansion or extra
"transfer layer": transfers are interlayer **edges**.
``time_min`` measures minutes; ``capacity_per_hour`` is a throughput proxy.
``cost_min`` is the distance used by weighted shortest paths.
The generic ``weight`` field remains one and is not used for routing.
All routes are undirected; timetables, demand and directional accessibility
are intentionally absent.

Implementing the Disruption
---------------------------

Reducing capacity alone would not change shortest paths using travel time.
We therefore declare an explicit, contestable proxy:

.. math::

   c_e = t_e / q_e,\qquad
   q_e = C_e/C_{e,\mathrm{baseline}}.

Baseline capacity fraction is one. Metro degradation sets it to 0.6;
metro generalized cost becomes ``time_min / 0.6``. Other routes and transfers
are unchanged. This inverse-capacity delay proxy is a **model assumption**,
not a queueing derivation or a forecast of actual waiting times.

.. literalinclude:: ../../scripts/book_companion.py
   :pyobject: disrupted_network
   :language: python

Service Before and After
------------------------

Our endpoint population is the ten unordered pairs of distinct physical
stations. The cost for a pair is the minimum over all start-mode/end-mode
replica choices; initial mode access and terminal exit are free.
Transfers during a route cost three minutes. All costs are positive.
Accessibility is the fraction of these pairs within 20 generalized minutes;
the second outcome is their mean generalized cost.

.. literalinclude:: ../../scripts/book_companion.py
   :pyobject: accessibility
   :language: python

.. include:: ../_build/evidence/transport.txt

The budgeted accessibility remains unchanged in this example, while mean
cost rises. Whether that is acceptable resilience depends on the declared
service budget; a rank swap alone could establish neither outcome.
The tests verify that no pair's best cost decreases when metro costs rise.

An Actual Cross-Layer Path Statistic
------------------------------------

For comparison, ``cross_layer_brokerage()`` uses weighted shortest paths on
the full replica graph. Its unordered endpoint pairs have distinct station
IDs **and distinct layers**. Each tied shortest path is equally likely;
endpoints receive no credit. Each internal replica receives its share of
each admissible pair's path, divided by the number of admissible pairs,
including disconnected pairs as zero contributions.
Person-level scores sum replica scores and may count two visits to different
replicas of the same station; they are not probabilities of visiting a
physical station exactly once.

.. include:: ../_build/evidence/transport_brokerage.txt

These numbers diagnose mediation of the specified cross-mode paths; the
service table, not the brokerage ranking, measures our resilience objective.
The distinction between multimodal state and transfer cost follows the
modeling problem discussed by [Gallotti2014]_, not an assertion that this
static fixture is a validated transport simulator.

When the Simpler Representation Is Enough
-----------------------------------------

``redundant_network()`` supplies a negative control: three identical
A--B--C--D--E route layers with uniform complete identity coupling.
The target is the rank ordering of **physical route degree**, not transfers.
All methods use the same population and ascending-ID tie break.

.. include:: ../_build/evidence/negative_control.txt

The projection's degree equals mean within-layer degree exactly; summed supra
degree is a positive affine transformation and gives the identical ranking.
No layer-specific information improves this target. We would choose the
projection: fewer states, no coupling parameter, same verified conclusion.
This result is limited to identical layers and this degree target, not a
theorem about betweenness or transport disruption. A new independent layer,
uneven coupling or a mode-specific service question invalidates the reduction.
