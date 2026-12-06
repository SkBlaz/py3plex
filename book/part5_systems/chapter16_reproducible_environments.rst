Reproducing This Edition, Not Just Its Version Number
=====================================================

The release number 2.0.94 alone does not identify this manuscript revision.
The **book-companion** CI artifact contains the rendered PDF, generated
evidence, exact committed source archive, dependency lock and environment
record. The PR's commit identifies the companion source; the manifest stores
its full 40-character Git SHA and whether the checkout was dirty.
A dirty local run is not silently described as a released result.
The release field is ``py3plex_version: 2.0.94``; it does not replace the
full source-commit field.

What Is Generated
-----------------

``scripts/book_companion.py`` writes to ``book/_build/evidence/``:

* ``commuter.json`` and the complete edge table;
* metric-scope, coverage and entity-aggregation tables;
* controlled social comparisons and raw bootstrap replicate arrays;
* gene-labelled selection/null frequencies;
* transport service costs, brokerage and the simpler-model control;
* two diagnostic figures, actual plan JSON/text and measured approximation;
* ``manifest.json`` with full input, script, lock and output SHA-256 hashes.

The Sphinx build regenerates these files before reading the manuscript.
Printed tables are includes from those outputs; there is no separately
hand-edited numerical result table.
Performance timings, PDF metadata and environment records are not expected
to be byte-identical across machines; seeded scientific outputs in the
locked environment are compared separately.

Exact Commands
--------------

After the locked installation described earlier, from the source root:

.. code-block:: bash

   .venv/bin/python -m pytest tests/test_book_companion.py
   .venv/bin/sphinx-build -W -b latex book book/_build/latex
   cd book/_build/latex
   pdflatex -halt-on-error -interaction=nonstopmode py3plex_book.tex
   pdflatex -halt-on-error -interaction=nonstopmode py3plex_book.tex
   pdflatex -halt-on-error -interaction=nonstopmode py3plex_book.tex
   cd ../../..
   .venv/bin/python scripts/check_book_pdf.py \
       book/_build/latex/py3plex_book.pdf

CI uses ``latexmk`` to perform the necessary reruns and fails on TeX errors
or clipped content; it no longer treats the existence of some PDF as success.
It records ``lscpu``, Python, TeX and OS metadata in ``environment.txt``.
The lock is the tested Python dependency closure; OS and TeX are separately
recorded, not falsely described as frozen by pip.

Canonical Network, Same Observation Model
-----------------------------------------

To revisit the running example under uncertainty, the generator applies the
same ``bootstrap_network()`` to the commuter fixture: four metro, three bus
and four walk observations are sampled independently within their modes,
with replacement and duplicate-presence collapse. All station replicas and
three-minute identity transfers remain. It reruns independent within-mode
betweenness, top-two selection, two-mode coverage and physical summation.

.. include:: ../_build/evidence/commuter_uq.txt

This estimates conditional selection variation under the declared
edge-observation model. It is not travel-demand uncertainty and not a
bootstrap of the weighted service-cost estimand. The raw arrays are in
``commuter_replicates.json``. Resilience under a metro-capacity scenario
was a different, explicitly deterministic calculation.

Reproduction Boundary
---------------------

Full graph hashes identify much more than node/edge/layer counts. They still
cannot make a synthetic dataset empirical or a weak observation model
credible. The artifact allows readers to inspect those choices directly,
including where the book refuses a stronger interpretation.
