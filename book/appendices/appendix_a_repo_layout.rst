Repository Layout and Scripts
=============================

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

Other Example Sources
---------------------

These directories are separate from the book companion:

* ``examples/getting_started/``: construction and initial queries.
* ``examples/io_and_data/``: loading and format conversion.
* ``examples/network_analysis/``: centrality and communities.
* ``examples/visualization/``: network plots.
* ``examples/dsl_zoo/``: DSL patterns.
* ``examples/out_of_core/``: streaming queries.
* ``examples/pipelines/``: workflow composition.
* ``examples/advanced/``: additional methods, including
  ``examples/advanced/example_graph_program.py``,
  ``examples/advanced/example_rewrite_engine.py`` and
  ``examples/advanced/example_metapath2vec.py``.

Where to Start to Reproduce Book Examples
-----------------------------------------

The authoritative book pipeline is ``scripts/book_companion.py``, not an
unspecified case-study folder. Its named entry points are
``commuter_network()``, ``social_network()``, ``biology_network()``,
``scope_demo()``, ``coverage_example()``, ``social_uncertainty()``,
``biology_audit()`` and ``disrupted_network()``.
``generate()`` writes every printed result.
