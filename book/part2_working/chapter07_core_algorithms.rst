.. _algorithms-chapter:

Three Methods with Explicit Computational Contracts
===================================================

Degree
------

Raw degree counts incident channels in the input graph, with an undirected
self-loop counted twice. In the commuter fixture there are no parallel
channels or loops, so it equals neighbor count.
Supra degree includes identity transfers. Layer-induced degree excludes them.
Our physical-degree baseline projects domain ties by union of endpoint
pairs, not by summing strengths.

Betweenness
-----------

Brandes' algorithm [Brandes2001]_ computes shortest-path mediation.
For unweighted graphs all edges cost one; **the presence of a field named
weight does not imply it is used**. Weighted NetworkX betweenness treats its
chosen attribute as distance, not strength.
For an undirected n-vertex graph, raw endpoint-excluding betweenness is
normalized by :math:`(n-1)(n-2)/2`. Unreachable pairs contribute zero.
The bridge calculation in the foundations chapter can be checked by hand.

The transportation statistic restricts endpoint pairs to distinct physical
stations in different modes, uses positive ``cost_min``, and normalizes by
that restricted pair count. It is therefore not NetworkX's default global
betweenness with a different name.

PageRank
--------

With row-normalized transition matrix P, teleportation vector u and damping
:math:`\alpha`, PageRank solves

.. math::

   \pi = \alpha P^\top\pi + (1-\alpha)u,\quad \sum_v\pi_v=1.

Dangling states redistribute through u. The gene-labelled example sets
:math:`\alpha=0.85`, uses uniform u and positive confidence as transition
strength. Its scores are normalized separately per induced layer and summed
at the physical-entity level. Confidence is never used as path distance.
The primary random-walk ranking source is [Brin1998]_.

Specification Map
-----------------

.. list-table::
   :header-rows: 1

   * - Operation
     - Input / transformation
     - Couplings / output
   * - DSL full betweenness
     - Full replica multigraph; unweighted exact Brandes
     - Included; normalized replica scores
   * - Independent layer betweenness
     - Induced single layer; simple presence graph
     - Excluded; normalized replica scores
   * - Social physical baseline
     - Union projection; unweighted exact Brandes
     - Removed; normalized person scores
   * - Biological PageRank
     - Layer multigraph; confidence transitions
     - Excluded; layer-normalized replica scores
   * - Transport cross-mode brokerage
     - Replica graph; positive generalized minutes
     - Included; restricted-pair replica scores
   * - Performance source sampling
     - One simple graph; 32 sampled sources, seed 42
     - None; approximate normalized vertex scores

Backend delegation is independent of these transformations. The same
NetworkX implementation can run on a projection or on replica states.
Approximation and stochastic sampling are additional properties, not
competing "native" and "delegated" method families.

Counterexample to Repeated Brokerage
------------------------------------

The two uncoupled paths in the foundations chapter give x maximum
betweenness in both layers. There is nevertheless no admissible cross-layer
path. ``disconnected_paths()`` and ``cross_layer_brokerage()`` are executable
in the companion and tested to return zero for every cross-layer score.
Use "repeatedly prominent in layer rankings" for such selections.
Community detection, embeddings and other families are navigation entries
in Appendix E, not additional unworked claims in this chapter.
