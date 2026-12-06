.. _testing-chapter:

Validation That Can Reject a Wrong Answer
=========================================

``tests/test_book_companion.py`` runs the same functions that generate
the manuscript's evidence. It checks values and assumptions, not merely
whether a result is nonempty.

An Independent Hand-Checked Oracle
----------------------------------

.. literalinclude:: ../../tests/test_book_companion.py
   :pyobject: test_bridge_hand_calculation_and_independent_path_enumeration
   :language: python

The explicit values come from the two-triangle calculation. The second
implementation enumerates shortest paths rather than using Brandes'
accumulation algorithm. Agreement tests an independently implemented
quantity under the same endpoint and unweighted-path assumptions.
It does not validate weighted or stochastic variants.

A Deliberate Scope Error
------------------------

.. literalinclude:: ../../tests/test_book_companion.py
   :pyobject: test_scope_contract_and_deliberate_error_is_caught
   :language: python

The grouped full-graph score must **not** equal the metro path's 2/3.
``pytest.raises`` verifies that the wrong assertion fails; the suite passes
only because it rejects the intentionally wrong scientific answer.
Replacing the exception context with an ordinary assertion makes that test
fail. This protects against mistaking row grouping for metric recomputation.

Remaining Controls
------------------

The suite checks 15 replica versus five physical IDs; route versus coupling
counts and degrees; missing replicas and tied coverage cutoffs; independent
layer recomputation; fixed-coupling bootstrap invariants; exact layer-degree
and confidence-multiset preservation in the null; no input mutation;
monotone transport service costs; physical-ID relabeling invariance; and the
simpler-model negative control. The generated manifest is checked against
every referenced file's full SHA-256.

The tests establish those declared contracts on small fixtures. They cannot
validate assay bias, realistic travel demand or causality, none of which
is represented by the inputs.
