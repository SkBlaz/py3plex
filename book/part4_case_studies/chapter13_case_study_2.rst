Gene-Labelled Networks: Selection Is Not Biological Evidence
============================================================

**Status: constructed synthetic example.** GA--GE are labels, not measured
genes. This example audits a selection rule and supplies no biological
validation. The previous edition's claim that four of ten genes were unchanged
by weighting is withdrawn because no dataset or script supported it.

Exact Construction and Estimand
-------------------------------

``biology_network()`` relabels the previous chapter's five-person fixture:
friendship becomes PPI, collaboration becomes regulation, mentorship becomes
coexpression. These are deliberately artificial, undirected layers; in a
real regulatory model the direction decision must be justified.
Edge confidence is deterministically assigned from the ordered sequence
0.25, 0.5, 0.75, 1.0. These are toy transition strengths, **not calibrated
probabilities** or distances.

Within each induced layer, weighted PageRank uses ``confidence`` as transition
strength, damping 0.85, uniform teleportation and dangling-node redistribution,
tolerance ``1e-12`` and maximum 1000 iterations. Parallel strengths are summed.
The unweighted baseline replaces all strengths with one.
Each run selects two replicas per layer and requires two layer hits.
Entity scores sum the independently normalized layer PageRanks; ties use
ascending gene-label ID. Couplings are excluded from both computations.

.. include:: ../_build/evidence/biology.txt

Only compliance with this rule has been established. A retained label is
neither "less likely to be an artifact" nor evidence of cross-pathway
involvement. The labels and confidence ordering are construction choices.

A Null That Respects Observability
----------------------------------

``biology_audit()`` produces 100 seeded configuration-model replicates.
Each layer retains the complete observed replica population, including
isolates, and every replica's degree. The model pairs stubs independently
within each layer, allowing loops and parallel edges. It randomly assigns
the original layer's confidence multiset to those edges.
Identity edges remain fixed. PageRank runs on the resulting layer
**multigraph**, retaining parallel channels; it does not simplify the null
back to a presence graph.

The last column reports the fraction of null replicates in which the same
top-two/coverage procedure retains each label. It is a null retention
frequency, not a p-value or artifact probability.
Preserved high degree can itself explain frequent selection. The null
ignores shared assay bias and dependence between layers, and its loop model
may be unsuitable for a real interaction assay.

Why We Stop Short of Biological Interpretation
----------------------------------------------

A genuine biological analysis needs identified assay snapshots, documented
observability, and an independent target not used to define the layers
(for example, prospectively held-out functional measurements).
This companion contains **no such target**, so no biological mechanism,
enrichment, predictive accuracy or validation claim is made.
deepNF [Gligorijevic2018]_ is a primary source for a different, evaluated
protein-function prediction method, not external validation of our toy
selection rule. Repeated prominence can nominate candidates for that next
experiment; it cannot substitute for it.
