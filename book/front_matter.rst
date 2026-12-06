Front Matter
============

Audience and Examples
---------------------

This book assumes intermediate Python and familiarity with adjacency,
degree and shortest paths. It follows five stations through three mode
layers: metro, bus and walk. Transfers are explicit interlayer edges,
not a fourth layer. ``commuter_network()`` in
``scripts/book_companion.py`` constructs this running example.

The social and gene-labelled examples use separate fixtures.
**All case studies are constructed synthetic examples, not empirical
findings.** Tables, figures and plan outputs are generated during the build
from the companion source.

How to Read This Book
---------------------

**Parts I--II** calculate degree and betweenness, construct the commuter
graph and compare its visualizations. **Part III** tests DSL scope,
coverage and approximation. **Part IV** compares representations, reruns
selection under resampling, and calculates a transport disruption.
**Part V** supplies the tests and reproduction commands.
Appendix E links to APIs not used in these calculations.

Acknowledgment and Citation
---------------------------

Cite [Skrlj2019a]_ for the toolkit. The bibliography also supplies the
citation for this book edition.

License
-------

The py3plex library is released under the MIT License; this book text is released under CC BY 4.0.

.. note::
   **Version Information:** This book edition is version 2.0.94 (2026), aligned with py3plex 2.0.94 and Python 3.8+ runtime support.

   The tested companion uses CPython 3.12 on Linux and
   ``book/requirements.lock``. See the companion artifact for its exact
   source commit and full output hashes.
