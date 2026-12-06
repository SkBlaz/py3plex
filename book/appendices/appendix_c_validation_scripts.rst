Executable Validation Sources
=============================

All scientific-answer checks for this edition are in
``tests/test_book_companion.py``. Run them in the locked companion
environment, not an arbitrary release environment:

.. code-block:: bash

   .venv/bin/python -m pytest tests/test_book_companion.py -v

The detailed contracts are named test functions. For a relabeling invariant
and the simpler-representation comparison:

.. literalinclude:: ../../tests/test_book_companion.py
   :pyobject: test_relabeling_invariant_and_simpler_representation_negative_control
   :language: python

These tests check defined quantities, rather than placeholders named
``invariant_holds`` or ``compare_semantics``. The main testing chapter
also rejects an intentionally wrong scope assertion.

The complete transport check is
``test_disruption_changes_cost_not_input_and_service_is_monotone`` in the
same test file. It verifies the modified capacity and distance fields,
unchanged non-metro edges, preservation of the input graph, and
nondecreasing best cost for every reachable replica pair. The transport
chapter includes the construction and service functions under test.
