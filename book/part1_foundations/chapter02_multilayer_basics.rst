.. _multilayer-basics-chapter:

Multilayer Basics: Calculate Before Interpreting
================================================

Following [Kivelä2014]_ and [Domenico2013]_, write
:math:`\mathcal M=(V,L,V_M,E_{\rm intra},E_{\rm inter})`, where
:math:`V_M\subseteq V\times L` is the replica population.
py3plex stores a replica as ``(physical_id, layer_id)``. Edges can join
replicas within or across layers; an identity edge is only one possible
kind of interlayer edge.

Counts and Degree
-----------------

Our commuter fixture has five physical stations and three modes, hence
15 replicas. Every replica participates in one mode and has two identity
edges to the other modes. Its total degree therefore differs from its
within-mode degree:

.. include:: ../_build/evidence/coupling_degree.txt

These are raw counts, not normalized centralities. Uniform coupling adds
two neighbors even to a mode-isolated replica. The total is not a count of
route connections. In the DSL, grouping rows by layer does not remove these
edges; the scope chapter verifies the degree exception explicitly.

A Degree-Two Bridge, Calculated
-------------------------------

``bridge_graph()`` is two triangles ``a,b,c`` and ``d,e,f`` joined by
``c--x--d``. Its complete edge list is:

.. literalinclude:: ../../scripts/book_companion.py
   :pyobject: bridge_graph
   :language: python

Raw betweenness counts the fraction of shortest paths between unordered
distinct endpoints that pass through a node, excluding the endpoints:

.. math::

   B(v)=\sum_{\{s,t\}\subseteq V\setminus\{v\}}
         \frac{\sigma_{st}(v)}{\sigma_{st}}.

.. include:: ../_build/evidence/micro.txt

There are three nodes on each side of x. All nine left/right pairs pass
through it, so its raw betweenness is nine despite degree two. For c,
two left nodes can reach four right-side nodes only through c, giving
eight. Bridging position is not high degree.
On an undirected graph of seven nodes, normalized betweenness divides these
counts by :math:`(7-1)(7-2)/2=15`.

Now duplicate the graph into two layers and connect corresponding replicas
with one identity edge each. Those unit-cost edges participate in
unweighted supra shortest paths:

.. include:: ../_build/evidence/micro_replicas.txt

The computation population is now 14 replicas, not seven people. The raw
scores include paths between layers; normalized values would divide by
:math:`(14-1)(14-2)/2=78`. Summing the two replicas is an explicit new
person-level statistic, not the original graph's betweenness.

Repeated Prominence Is Not Transfer Brokerage
---------------------------------------------

Two disjoint paths ``a--x--b``, one per layer, have no interlayer edges.
x is the unique maximum-betweenness node in each and meets a top-one
coverage rule, yet no path crosses layers.

.. include:: ../_build/evidence/counterexample.txt

Coverage establishes repeated membership in selected groups. A transfer
brokerage claim additionally needs interlayer paths, endpoint rules and a
transfer-cost model. The transportation chapter defines and computes one.

One Reusable Analysis Checklist
-------------------------------

1. Specify vertices, edges, direction, weights and missingness.
2. Name the computation graph and endpoint population; give normalization.
3. State returned units and the replica-to-entity aggregation and tie rule.
4. Separate metric computation from selection and coverage.
5. Define the perturbation or null model and rerun the complete procedure.
6. Archive scripts, locked environment, full hashes and generated evidence.

Later chapters perform these steps rather than repeating this checklist.
