Front Matter
============

About This Book
---------------

**Practical Multilayer Network Analysis with Py3plex** is a technical handbook for readers who already know basic graph analytics and want to make better modeling decisions on multilayer data.

This is not a complete API catalog. It is a working text about representation, inference, failure modes, and reproducibility.

Scope and Reader Contract
-------------------------

The core narrative is organized around four questions:

1. When does multilayer modeling change the scientific conclusion?
2. Which py3plex implementation choices are consequential for that conclusion?
3. Which approximations are acceptable under realistic constraints?
4. How do we make the workflow auditable and reproducible?

The book assumes intermediate Python fluency, familiarity with standard graph concepts, and comfort reading short mathematical arguments.

How to Read This Book
---------------------

Read the book as a staged argument. **Part I** defines and calculates semantics;
**Part II** constructs and visualizes the canonical network; **Part III** tests
query scope and selection; **Part IV** reports generated synthetic comparisons,
including a simpler-model negative control; **Part V** reproduces and validates
the calculations. The appendices provide source navigation and build commands.

What This Book Deliberately Does Not Do
---------------------------------------

* It does not claim that multilayer modeling is always superior.
* It does not treat convenience interfaces as methodological guarantees.
* It does not equate reproducible code execution with valid scientific inference.

About the Software
------------------

This edition targets **py3plex 2.0.94**. Backend delegation alone does not
flatten a replica graph. The relevant chapters specify transformations and
tested computation graphs, not a native/delegated dichotomy.

Conventions
-----------

* Claim-bearing listings are included from the executable companion source.
* All case studies are constructed synthetic examples, not empirical findings.
* Numerical tables, plots and plan outputs are generated during the build.
* We label whether a statement is a **concept**, **implementation choice**, **approximation**, or **workflow recommendation**.
* Caveats are presented inline where methods are introduced.

Acknowledgment and Citation
---------------------------

If py3plex contributes to published work, cite the primary toolkit paper:

Skrlj, B., Kralj, J., and Lavrac, N. (2019). *Py3plex toolkit for visualization and analysis of multilayer networks*. Applied Network Science, 4(1), 94. DOI: ``10.1007/s41109-019-0203-7``.

License
-------

The py3plex library is released under the MIT License; this book text is released under CC BY 4.0.

Running Example Used Throughout
-------------------------------

Across Parts I--V we revisit five stations in three mode layers: metro, bus
and walk. Transfers are explicit interlayer edges, not a fourth layer.
``commuter_network()`` in ``scripts/book_companion.py`` defines the sole
canonical fixture. Social resampling is demonstrated on a separately
identified synthetic relation network; no domain outcomes are inferred.

.. note::
   **Version Information:** This book edition is version 2.0.94 (2026), aligned with py3plex 2.0.94 and Python 3.8+ runtime support.

   The tested companion uses CPython 3.12 on Linux and
   ``book/requirements.lock``. See the companion artifact for its exact
   source commit and full output hashes.
