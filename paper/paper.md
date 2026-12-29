---
title: 'Py3plex 2.0: Declarative Workflows for Multilayer Network Science' 

tags: 
- Python
- network science
- multilayer networks
- heterogeneous networks
- graph embedding
- visualization

authors:
  - name: Evgenija Popchanovska
    equal-contrib: true
    affiliation: 2
  - name: Boshko Koloski
    orcid: 0000-0002-7330-0579
    affiliation: 1
  - name: Yana Melnyk
    affiliation: 4
  - name: Benjamin Renoust
    orcid: 0000-0003-2692-9056
    affiliation: 3
  - name: Blaž Škrlj
    orcid: 0000-0002-9916-8756
    equal-contrib: true
    affiliation: 1

affiliations: 
- index: 1
  name: Jožef Stefan Institute, Ljubljana, Slovenia
- index: 2
  name: Faculty of Computer Science and Engineering, Skopje, North Macedonia
- index: 3
  name: Institute for Datability Science Osaka University, Japan
- index: 4
  name: Epitech - L'école de l'excellence informatique
date: 22 September 2026
bibliography: paper.bib
---

# Summary

Py3plex is a Python library for analyzing and visualizing multilayer networks. A *layer* records one kind of relationship or the relationships observed during a particular period [@kivela2014; @boccaletti2014]. In a network of scientists, one layer might connect coauthors and another might connect researchers who share a grant.

A Py3plex *query* specifies what to measure and how to compare the results across layers. One query in Python can rank scientists separately by number of coauthors and number of grant partners, then find the names common to both top-ten lists. To assess the effect of missing records, Py3plex 2.0 can repeat the query after removing edges at random and report how often each scientist appears on both lists.

Two community detection  algorithms may divide the scientists into different research communities. Py3plex 2.0 compares the resulting partitions by *description length*, the estimated number of bits needed to record who belongs to each group and, given those groups, who collaborates with whom.

# Statement of Need

Researchers studying social and biological networks often want to find nodes with many connections in several layers. They might rank nodes by degree (the number of incident edges) and keep those that rank among the top $k$ in at least $m$ layers.

To reproduce the result, a colleague needs to know which layers were selected, how nodes were matched across layers, and whether the degree count included edges between layers. In a script, these decisions may be buried in separate steps that filter edges and join tables.

Researchers can specify these choices in a Py3plex query and check for an ambiguous definition of degree before running it. A colleague can rerun a supported query from a single file containing the query, its parameters, the random seed, and a network snapshot.

When the graph is too large to fit in memory, Py3plex can read the edge list in batches to count edges above a weight threshold for each pair of source and target layers.

# State of the Field

NetworkX [@networkx] and igraph [@igraph] can store layer labels as attributes. Both pymnet [@pymnet] and multiNetX [@multinex] represent layers explicitly. In pymnet, a layer can denote a particular relationship at a particular time. For network analysis and visualization, muxViz [@muxviz] runs in R and Tulip [@Tulip] offers Python bindings. @Panayiotou2024 found that the multilayer packages they surveyed shared few operations and often implemented them differently.

For example, in 100 samples of the collaboration network, a scientist might appear 50 times on each top-ten list. The two sets of 50 samples could be identical or entirely disjoint. To find out how often the scientist appears on both lists, we have to match the lists within each sample.

Adding a ranking function to NetworkX or pymnet would still leave researchers to resample the network and match the lists themselves. Py3plex already handled layer selection, ranking, and matching. Rather than reimplement those operations in another library, we extended the Py3plex query engine to repeat them together on each sample. We retained NetworkX for graph storage and traversal.

# New functionality in Py3plex 2.0

@skrlj2019conference described network decomposition, statistical analysis, and a layout that arranges layers along a diagonal. Py3plex draws the layers and the edges between them with Matplotlib [@hunter2007]. The journal article [@skrlj2019toolkit] covered slicing, aggregation, traversal, and the use of node embeddings to speed up layout calculations.

Py3plex 1.x introduced the query language, including sliding time windows and *coverage filters* that select nodes by the number of layers in which they meet a criterion. Researchers could also compare community assignments across runs, compute spectral embeddings of node-layer pairs, and rerun supported queries on saved network snapshots.

## Resampling complete queries

Py3plex 1.x resampled edges for individual measures but reused the original graph when repeating a full query. In 2.0, each run can draw edges with replacement or drop each edge independently with a specified probability. Repeating community detection after random deletions, for instance, gives an estimate of how stable each node's community assignment is in each layer.

When approximating betweenness centrality, researchers can now choose the number of source nodes independently of the number of bootstrap samples. An analysis might use 500 bootstrap networks and compute shortest paths from 100 randomly chosen nodes in each.

## Comparing community partitions

Py3plex 1.x reported description length only when fitting a stochastic block model (SBM). In an SBM, the probability of an edge between two nodes depends on their group memberships [@holland1983]. Version 2.0 scores a partition regardless of how it was obtained. We can now compare the partitions that Louvain [@blondel2008] and Leiden [@traag2019] find on the same network when both optimize multilayer modularity [@mucha2010].

Splitting a community can make the edges easier to describe, but it takes extra bits to record the new group. The minimum description length principle [@rissanen1978] favors the partition with the lowest total cost in bits. Py3plex estimates both costs for each layer and adds a term for edges between layers. This term accounts for how communities in one layer align with those in another. The score ignores edge weights and counts parallel edges as one.

## Evaluating link prediction

An embedding represents each node-layer pair as a vector. The link prediction test in 1.x accepted precomputed vectors. If the model had learned them from the full network, they could already contain information about the test edges.

The 2.0 evaluator removes each test edge and all edges parallel to it before fitting the embedding model. Edges linking copies of the same node stay in the training graph and are never prediction targets. The evaluator uses logistic regression from scikit-learn [@pedregosa2011] to distinguish observed edges from node pairs with no edge in the original graph.

## Query identity and planning

In 1.x, a compiled query for the top five nodes in each layer could have the same identifier as one for the top ten. The identifier now includes the cutoff and the number of bootstrap samples. Before reusing a cached result, Py3plex also checks the graph structure and attributes, parameter values, and execution settings.

Py3plex runs the query as written. The planner can show the original plan alongside a proposed revision and list the rules it applied. In the proposed plan, two identical requests for node degree appear as a single calculation.

# Software Design

We store all layers in one NetworkX multigraph so that standard shortest-path algorithms can follow edges across layers. Each node has a `(node_id, layer_id)` key. A scientist present in both layers appears twice in the graph. We match the two entries by `node_id` when comparing rankings.

For numerical algorithms, Py3plex builds a sparse supra-adjacency matrix on demand with NumPy [@harris2020] and SciPy [@virtanen2020]. Each node-layer pair has one row and one column. A matrix entry sums the weights of parallel edges, so we keep the multigraph to preserve the attributes of individual edges.

In a multiplex network, the same entities appear in every layer. When Py3plex connects copies of an entity across layers, it labels each new edge `coupling` to distinguish it from an observed edge.

We keep grouping and edge selection separate so researchers can compare total degrees within a layer. A scientist with three coauthors and one coupling edge has degree four by default, even in a ranking restricted to the coauthorship layer. The degree falls to three if we count only edges within that layer.

The query builder stores operations in an abstract syntax tree. Py3plex binds parameters and looks up layer names only when the query runs. This lets us reuse a query on successive snapshots or resampled networks, but a misspelled layer name may go unnoticed until we check the query against a network.

# Research impact statement

Researchers have used Py3plex to visualize gene communities in a study of grapevine infection over time [@SkrljEtAl2021] and to compare networks constructed from nine languages [@SkrljPollak2019]. @Panayiotou2024 included Py3plex in their comparison of the operations and scalability of multilayer network packages.

# Availability

Py3plex is available from [PyPI](https://pypi.org/project/py3plex/). The [GitHub repository](https://github.com/SkBlaz/py3plex) contains the source code, documentation, and examples. Py3plex uses the MIT license. The bundled Infomap code [@rosvall2008] is licensed separately under the GNU Affero General Public License, version 3 or later.

# Author contributions

Evgenija Popchanovska and Blaž Škrlj contributed equally to developing Py3plex 2.0 and writing the manuscript. Škrlj led the software development. Boshko Koloski, Yana Melnyk, and Benjamin Renoust each reviewed the code, contributed fixes, and helped revise the manuscript.

# AI usage disclosure

The authors designed the software and wrote the initial code and manuscript. They used OpenAI Codex for coding and refactoring, and GitHub Copilot and Claude Code for implementation and testing. Google Gemini, OpenAI ChatGPT, and Anthropic Claude assisted with earlier drafts. During revision, the authors used Codex (GPT-6) and GitHub Copilot to edit the manuscript and check it against the code. They also used Copilot to check the references. The authors are responsible for reviewing and validating all AI-assisted material.

# Acknowledgements

The Slovenian Research Agency supported this work through projects P2-0103, PR-12394, and GC-0002 (Large Language Models for Digital Humanities). The European Union's Horizon Europe research and innovation program also supported this work under grant agreement No. 101214398 (ELLIOT). Views and opinions expressed are, however, those of the author(s) only and do not necessarily reflect those of the European Union or the European Commission. Neither the European Union nor the European Commission can be held responsible for them.

We thank Py3plex users and contributors for feedback that helped improve the library.

# References
