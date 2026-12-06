.. _data-loading-chapter:

Constructing One Canonical Commuter Fixture
===========================================

**Status: synthetic.** A--E are physical station IDs, not real locations.
Each appears in ``metro``, ``bus`` and ``walk``. A walk is an ordinary
within-mode route; changing modes is an interlayer identity edge.
No temporal aggregation, hidden dataset or automatic multiplex coupling
is used.

Domain Edge Table
-----------------

.. include:: ../_build/evidence/commuter_edges.txt

All rows are undirected. There is one channel per listed endpoint pair.
Every station has a three-minute transfer between each unordered pair of
its modes, producing 15 additional edges. Transfers carry ``type="coupling"``
and routes ``type="route"``. The metro capacity proxy is 1000 per hour;
other domain routes use 200. Initial ``cost_min`` equals ``time_min``.
``weight=1.0`` is only a generic strength field.
Bus-only station isolates remain in the replica population.

Construction Function
---------------------

The complete, executable function is printed from the source used by the
build, not maintained as a separate pseudocode listing:

.. literalinclude:: ../../scripts/book_companion.py
   :pyobject: commuter_network
   :language: python

The long function may span pages; each expression is source-wrapped.
The companion's ``commuter.json`` serializes nodes, per-edge attributes,
identity edges and multigraph keys. Its full SHA-256 is in ``manifest.json``.
Counts alone cannot identify this graph.

Validation and Import Boundaries
--------------------------------

Dictionary node input preserves explicit identity and layer; dictionary edge
input specifies both endpoint layers. A label such as ``Metro`` would be a
different layer, not an alias. Normalize labels in the source acquisition
step only if domain rules justify equivalence.

For a new dataset, define its parsing and missingness policy separately;
this fixture makes no claim that CSV parser success validates scientific
data. The later metric and disruption chapters use this exact graph without
changing station IDs, adding bikes or silently adjusting transfer costs.
