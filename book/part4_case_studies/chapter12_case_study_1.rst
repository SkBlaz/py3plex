Social Multiplex: A Controlled Synthetic Comparison
===================================================

**Status: constructed synthetic example, not an empirical social study.**
People A--E and their relations are invented. No influence or communication
behavior was observed. All tables in this chapter are generated at build time
by ``scripts/book_companion.py``; CSVs and raw replicates accompany the PDF.
The earlier edition's P07/P12 rankings and stable-top-three narrative are
withdrawn: they had no reconstructible experiment.

Data and Controlled Design
--------------------------

``social_network()`` defines friendship as A--B--C--D--E,
collaboration as A--C, B--C, C--D, D--E, and mentorship as
A--D, B--D, C--D, D--E. Every person occurs in every layer.
Each unordered pair of a person's replicas has one identity edge.
All edges are undirected, with unit strength and unit path cost.

The first comparison changes **representation only**, holding the metric and
physical population fixed. The projection takes the union of domain ties,
collapses repeated endpoint pairs, and omits identity self-links.
The supra graph retains all 15 replicas and their identity edges.
Degree is an unnormalized neighbor count; supra degree includes identity
edges. Betweenness is unweighted shortest-path betweenness, endpoints excluded,
with NetworkX normalization on the respective graph's vertex count.
Supra person scores are the sum of their three replica scores.
Absolute normalized scores are not on the same scale across representations;
compare rankings, not a purported increase in influence.

.. include:: ../_build/evidence/social_control.txt

The table separates degree from betweenness: reading within either pair of
columns compares representation; moving between metrics changes the question.
In this constructed network, both representations retain D at the top.
Layers resolve differences among other people but do not overturn that
leading conclusion. A representation-sensitive tie break is not evidence
that one model is closer to social truth.

Selection Policy Is a Separate Intervention
-------------------------------------------

Now ``repeated_selection()`` explicitly induces each layer graph, removes
coupling edges, and computes normalized betweenness independently.
It retains exactly two replicas per layer, breaking equal scores by ascending
person ID. Coverage requires at least two layer selections. The final person
ranking sums **all three layer scores**, not only selected scores, and orders
eligible people by decreasing sum then ascending ID.
No absent replicas occur here; elsewhere they contribute zero to this sum.

.. literalinclude:: ../../scripts/book_companion.py
   :pyobject: repeated_selection
   :language: python

.. include:: ../_build/evidence/social_selection.txt

This is repeated within-layer prominence, not cross-layer brokerage.
The independent calculation uses a different graph and normalization from
supra betweenness. Coverage further changes the eligible population; neither
change can be attributed to representation alone.
The disconnected-path counterexample in the algorithms chapter explains why
the word "broker" would overstate this result.

Rerunning the Whole Procedure
-----------------------------

``social_uncertainty()`` uses 100 replicates from NumPy's generator, seed 42.
Within each layer, it samples that layer's four observed edges **with
replacement**, using four draws. Repeated draws collapse to presence, so
distinct ties can disappear. All replicas and all identity edges remain.
Different layers are sampled independently. Every replicate reruns the
layer-specific betweenness, top-two rule, coverage, entity summation and final
top-three selection.

This is a specified edge-observation bootstrap model, not an estimate of
survey uncertainty: it assumes exchangeable observations within layers and
ignores correlations between people's ties. Missingness and correlated
construction bias are not accounted for. The fixed couplings are irrelevant
to the layer-only calculation; they would matter to supra-path uncertainty.
See [Efron1979]_ for the resampling principle, not for validation of this
particular network observation model.

.. include:: ../_build/evidence/social_uq.txt

Ranks above describe the score ordering of **all five people** in each
replicate, including those subsequently excluded by coverage.
Top-three frequency instead counts membership in the **final eligible**
top-three set; that set may contain fewer than three people.
Zero-score ties use ascending IDs, which explains why a person with zero
betweenness can still be selected. Eligibility is not substantive importance.

For ordering D relative to C, the paired difference is computed within each
replicate before summarization:

.. include:: ../_build/evidence/paired.txt

The printed 5%--95% ranges are empirical replicate quantiles, not claims of
90% population coverage. A difference range crossing zero precludes a
uniform ordering under this model. Marginal score-interval overlap would not
answer the paired question. The full arrays are in
``social_replicates.json``; this chapter makes no stable-top-three claim.
