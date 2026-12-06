.. _appendix-e:

Versioned Capability Navigation
===============================

These links pin the py3plex 2.0.94 source baseline. For the revised
manuscript and companion, use the exact source commit in its manifest.

* `Replica data structures
  <https://github.com/SkBlaz/py3plex/tree/dc3791d4bbea9cbcd8a1554f4c14d22898dcb7a4/py3plex/core>`_
  and `DSL builder, registry and executor
  <https://github.com/SkBlaz/py3plex/tree/dc3791d4bbea9cbcd8a1554f4c14d22898dcb7a4/py3plex/dsl>`_.
* `Algorithms and community detection
  <https://github.com/SkBlaz/py3plex/tree/dc3791d4bbea9cbcd8a1554f4c14d22898dcb7a4/py3plex/algorithms>`_
  (``py3plex/algorithms``), with robustness helpers in ``py3plex/centrality``.
* `Algebraic paths, closures and fixed points
  <https://github.com/SkBlaz/py3plex/tree/dc3791d4bbea9cbcd8a1554f4c14d22898dcb7a4/py3plex/algebra>`_
  (``py3plex/algebra``), and `semiring registry and witnesses
  <https://github.com/SkBlaz/py3plex/tree/dc3791d4bbea9cbcd8a1554f4c14d22898dcb7a4/py3plex/semiring>`_.
* `Embedding primitives and evaluation
  <https://github.com/SkBlaz/py3plex/tree/dc3791d4bbea9cbcd8a1554f4c14d22898dcb7a4/py3plex/ml/embedding>`_
  (``py3plex/ml/embedding``), and `NetMF / MetaPath2Vec
  <https://github.com/SkBlaz/py3plex/tree/dc3791d4bbea9cbcd8a1554f4c14d22898dcb7a4/py3plex/embeddings>`_.
* `Static DSL analysis
  <https://github.com/SkBlaz/py3plex/tree/dc3791d4bbea9cbcd8a1554f4c14d22898dcb7a4/py3plex/dsl/lint>`_
  (``py3plex/dsl/lint``), and `GraphProgram / rewrites
  <https://github.com/SkBlaz/py3plex/tree/dc3791d4bbea9cbcd8a1554f4c14d22898dcb7a4/py3plex/dsl/program>`_
  (``py3plex/dsl/program``).
* `Meta-analysis pooling
  <https://github.com/SkBlaz/py3plex/tree/dc3791d4bbea9cbcd8a1554f4c14d22898dcb7a4/py3plex/meta>`_
  (``py3plex/meta``), and `experiment records
  <https://github.com/SkBlaz/py3plex/tree/dc3791d4bbea9cbcd8a1554f4c14d22898dcb7a4/py3plex/experiments>`_.
* `Streaming query execution
  <https://github.com/SkBlaz/py3plex/tree/dc3791d4bbea9cbcd8a1554f4c14d22898dcb7a4/py3plex/out_of_core>`_
  (``py3plex/out_of_core``), and `optimizer metadata
  <https://github.com/SkBlaz/py3plex/tree/dc3791d4bbea9cbcd8a1554f4c14d22898dcb7a4/py3plex/optimizer>`_.
* `Dynamics
  <https://github.com/SkBlaz/py3plex/tree/dc3791d4bbea9cbcd8a1554f4c14d22898dcb7a4/py3plex/dynamics>`_,
  `uncertainty
  <https://github.com/SkBlaz/py3plex/tree/dc3791d4bbea9cbcd8a1554f4c14d22898dcb7a4/py3plex/uncertainty>`_,
  `I/O
  <https://github.com/SkBlaz/py3plex/tree/dc3791d4bbea9cbcd8a1554f4c14d22898dcb7a4/py3plex/io>`_
  and `visualization
  <https://github.com/SkBlaz/py3plex/tree/dc3791d4bbea9cbcd8a1554f4c14d22898dcb7a4/py3plex/visualization>`_.

Exact arguments and optional dependency requirements live in those source
docstrings and tests.

.. _gui-chapter:

Experimental Interface
----------------------

The `GUI source
<https://github.com/SkBlaz/py3plex/tree/dc3791d4bbea9cbcd8a1554f4c14d22898dcb7a4/gui>`_
is separate from the companion build. GUI state and exports are not tested
as a replay path for these calculations. To reproduce a ranking explored
interactively, record its data, metric, selected layers and parameters in
a script; :ref:`dsl-chapter` shows why equal-looking layer selections can
compute different scores.
