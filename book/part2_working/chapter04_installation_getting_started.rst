.. _installation-chapter:

Installation and the First Reproduced Calculation
=================================================

For ordinary use of the release, install ``py3plex==2.0.95`` rather than an
unbounded latest version. For this book's outputs, use the companion archive
and its exact source checkout: the manuscript revision need not be included
in the published package with that version number.

On CPython 3.12, from the companion source root:

.. code-block:: bash

   python -m venv .venv
   .venv/bin/python -m pip install --require-hashes \
       -r book/requirements.lock
   .venv/bin/python -m pip install --no-deps \
       --no-build-isolation .
   .venv/bin/python scripts/book_companion.py
   .venv/bin/python -m pytest tests/test_book_companion.py

The lock includes build tools and every Python dependency, but not TeX or
the operating system. CI records the runner and tool versions separately.
Linux is the tested companion platform; Windows activation syntax differs.
The generator performs no external data downloads.

The first test verifies the commuter graph's 15 replicas, five physical
stations, 11 domain routes and 15 identity transfers. It also checks exact
metro degrees and the hand-counted bridge betweenness from the foundations
chapter. Import success alone would not establish these quantities.
For container identity and the PDF build command, see Appendix B and the
reproducibility chapter.
