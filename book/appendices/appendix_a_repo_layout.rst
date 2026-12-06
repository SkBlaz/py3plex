Repository Layout and Scripts
=============================

This appendix is a compact navigation map, not a full manual.

Repository Map (Condensed)
--------------------------

.. code-block:: text

    py3plex/
    ├── py3plex/      # Main package
    ├── tests/        # Automated validation and regression checks
    ├── examples/     # Runnable examples by topic
    ├── book/         # This manuscript source
    ├── docfiles/     # Sphinx documentation source
    ├── gui/          # Experimental web interface
    ├── pyproject.toml
    └── Makefile

The main package is organized around analytical concerns: representation
(``core/``), inference (``algorithms/`` and ``centrality/``), query workflows
(``dsl/``), simulation (``dynamics/``), data interchange (``io/`` and
``out_of_core/``), algebraic path/query machinery (``algebra/`` and
``semiring/``), embeddings (``embeddings/`` and ``ml/embedding/``), experiment
tracking (``experiments/``), uncertainty quantification (``uncertainty/``),
visual outputs (``visualization/``), meta-analysis (``meta/``), and
cost/planning support (``optimizer/`` and ``dsl/program/``).

Chapter-to-Example Map
----------------------

:ref:`installation-chapter`
  ``examples/getting_started/`` for minimal verified runs.

:ref:`data-loading-chapter`
  ``examples/io_and_data/`` for loading and format-conversion patterns.

:ref:`algorithms-chapter`
  ``examples/network_analysis/`` for centrality, communities, and dynamics.

:ref:`visualization-chapter`
  ``examples/visualization/`` for rendering-oriented examples.

:ref:`dsl-chapter` and :ref:`advanced-dsl-chapter`
  ``examples/dsl_zoo/`` for DSL patterns and reusable snippets.

:ref:`advanced-dsl-chapter`
  ``examples/advanced/example_graph_program.py`` and
  ``examples/advanced/example_rewrite_engine.py`` for program/rewrite examples;
  ``examples/out_of_core/`` for streaming query examples.

:ref:`algorithms-chapter`
  ``examples/advanced/example_metapath2vec.py`` and related embedding examples
  for the current embedding surface.

:ref:`advanced-dsl-chapter`
  ``examples/pipelines/`` for pipeline and workflow composition examples.

:ref:`gui-chapter`
  ``gui/`` for local GUI setup and interaction flow.

Where to Start to Reproduce Book Examples
-----------------------------------------

The authoritative book pipeline is ``scripts/book_companion.py``, not an
unspecified case-study folder. Its named entry points are
``commuter_network()``, ``social_network()``, ``biology_network()``,
``scope_demo()``, ``coverage_example()``, ``social_uncertainty()``,
``biology_audit()`` and ``disrupted_network()``.
``generate()`` writes every printed result. The broader example map above
is optional navigation; those scripts are not the source of book findings.

Key Commands (Minimal)
----------------------

.. code-block:: bash

    .venv/bin/python scripts/book_companion.py
    .venv/bin/python -m pytest tests/test_book_companion.py

Use the locked installation first. The reproducibility chapter supplies the
exact PDF command and the CI companion artifact identifies the source commit.
