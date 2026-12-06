.. _data-loading-chapter:

Constructing the Commuter Network
=================================

**Status: synthetic.** A--E are physical station IDs, not real locations.
Each appears in ``metro``, ``bus`` and ``walk``. A walk is an ordinary
within-mode route; changing modes is an interlayer identity edge.
The constructor adds routes and transfers explicitly, without automatic
multiplex coupling.

Domain Edge Table
-----------------

.. include:: ../_build/evidence/commuter_edges.txt

All rows are undirected. There is one channel per listed endpoint pair.
Every station has a three-minute transfer between each unordered pair of
its modes, producing 15 additional edges. Transfers carry ``type="coupling"``
and routes ``type="route"``. The metro capacity proxy is 1000 per hour;
other domain routes use 200. Initial ``cost_min`` equals ``time_min``.
``weight=1.0`` is only a generic strength field.
The bus-only graph has two components, A--C--E and B--D.

Construction Function
---------------------

The function below is included from the companion source:

.. literalinclude:: ../../scripts/book_companion.py
   :pyobject: commuter_network
   :language: python

The companion's ``commuter.json`` serializes nodes, per-edge attributes,
identity edges and multigraph keys. Its full SHA-256 is in ``manifest.json``.
Counts alone cannot identify this graph.

Validation and Import Boundaries
--------------------------------

Dictionary node input preserves explicit identity and layer; dictionary edge
input specifies both endpoint layers. A label such as ``Metro`` would be a
different layer, not an alias. Normalize labels in the source acquisition
step only if domain rules justify equivalence.

For imported data, specify how missing layers, missing weights and
duplicate route records are handled. This constructor instead supplies
every replica and every edge attribute explicitly.
