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

Py3plex is a Python library for analyzing and visualizing multilayer networks. In these networks, the same entity may have different neighbors in each layer, and edges may also connect layers [@kivela2014; @boccaletti2014].

A Py3plex query specifies which layers to compare and how to match their results. Py3plex 2.0 can rerun the entire query on resampled networks to measure the stability of node rankings. The 2.0 series also introduces a description length score for community partitions and a link prediction test that withholds edges before model fitting.

# Statement of Need

An entity can have a high total degree in a multilayer network even if all its edges occur in a single layer. To identify hubs common to several layers, network scientists can select the $k$ highest-degree nodes in each layer and compute the intersection of the resulting sets of entity identifiers.

Removing an edge between two nodes can change the rank of a third node without changing its degree. Marginal confidence intervals for degree therefore do not determine the stability of the intersection. Py3plex specifies the ranking and intersection in a single query and repeats both operations on each resampled network.

# State of the Field

NetworkX [@networkx] and igraph [@igraph] can store layer labels as attributes. In pymnet [@pymnet] and MultiNetX [@multinex], layers are part of the network representation. Pymnet also supports multiple aspects, such as relation type and time. MuxViz [@muxviz] combines multilayer analysis and visualization in R, while Tulip [@Tulip] provides graph analysis and visualization with Python bindings.

Py3plex combines NetworkX graph storage with a domain-specific language in Python for specifying layer selection, cross-layer comparisons, and resampling in one query.

# New functionality in Py3plex 2.0

The 2019 conference paper described network decomposition, statistical analysis, and a diagonal projection for displaying layers and their connections [@skrlj2019conference]. The journal article also covered slicing, aggregation, traversal, and the use of node embeddings to speed up layout computation [@skrlj2019toolkit].

The 1.x releases introduced the Python query language, including coverage filters and sliding time windows. By version 1.1.7, Py3plex could estimate uncertainty in individual node measures, compare community assignments across runs, and compute spectral embeddings of node-layer pairs. For supported queries, a replay bundle stored the query and a snapshot of the input network together.

## Resampling complete queries

Version 1.1.7 resampled edges when bootstrapping individual measures but reused the input graph when propagating uncertainty through a whole query. Since 2.0.93, Py3plex can rerun the query after drawing edges with replacement or independently dropping each edge with a specified probability. For the intersection defined above, an entity's selection frequency is the fraction of replicates in which it ranks among the top $k$ in every selected layer.

For approximate betweenness centrality, version 2.0.9 separated the number of source nodes sampled for shortest-path calculations from the number of bootstrap replicates specified for the query. An analysis might use 100 source nodes on each of 500 bootstrap networks.

## Comparing community partitions

In 1.x, Py3plex reported a minimum description length score only for fitted stochastic block models. Version 2.0.2 added a score that takes a network and a partition as inputs. We can therefore compare Louvain and Leiden partitions of the same network.

The score favors partitions that require fewer bits to encode community assignments and edges within each layer. A separate term for inter-layer edges can distinguish partitions that group nodes identically within layers but align communities differently across layers. The model counts parallel edges once and ignores edge weights.

## Evaluating link prediction

The 1.x routine split examples into training and test sets after receiving precomputed embeddings, which could already encode the test links. The evaluator added in 2.0.95 removes all parallel edges for each held-out pair of node-layer endpoints before fitting the embedding model. It draws negative examples from pairs with no edge in the original graph. Links between copies of the same node in different layers remain in the training graph and are excluded from prediction targets.

## Query identity and planning

In 1.x, compiled queries that differed only in bootstrap sample count or per-layer ranking cutoff could share an identifier. Since 2.0.7 the identifier includes both settings. Before reusing a result, the compiled-query cache also checks graph structure and attributes, parameter values, and execution settings.

On request, the 2.0 planner shows the original and rewritten logical plans and identifies the rules applied. For example, it can merge duplicate requests for degree in the plan. These rewrites are diagnostic: the executor still evaluates the original query.

# Software Design

We use `(node_id, layer_id)` pairs as keys in a NetworkX `MultiGraph` or `MultiDiGraph`. This representation preserves parallel edges and allows layers to contain different sets of nodes. When loading a multiplex network, Py3plex can connect copies of the same node across layers. A `coupling` tag distinguishes these generated edges from observed ties.

Grouping nodes by layer changes which nodes are ranked together. The default degree count still includes inter-layer edges. Computing degree on the subgraph induced by a single layer excludes them. For matrix-based methods, Py3plex builds a sparse supra-adjacency matrix with within-layer edges in the diagonal blocks and inter-layer edges in the off-diagonal blocks.

The query builder constructs an abstract syntax tree independently of the network. Py3plex binds parameter values and resolves layer names at execution time, so the same tree can be reused across network snapshots.

# Research impact statement

Earlier versions of Py3plex were used to visualize gene communities in a temporal study of grapevine infection [@SkrljEtAl2021] and to compare networks constructed from nine languages [@SkrljPollak2019]. @Panayiotou2024 included Py3plex in a comparison of multilayer software that examined operator coverage and scalability.

# Availability

Py3plex is released under the MIT licence. The repository also contains third-party Infomap code distributed under the GNU Affero General Public License version 3 or later. The source code, documentation and examples are available on [GitHub](https://github.com/SkBlaz/py3plex), and the package is available on [PyPI](https://pypi.org/project/py3plex/).

# Author contributions

Evgenija Popchanovska and Blaž Škrlj contributed equally to developing Py3plex 2.0 and writing the manuscript. Škrlj also directed the software engineering effort. Boshko Koloski, Yana Melnyk, and Benjamin Renoust each reviewed the code, contributed fixes, and helped revise the manuscript.

# AI usage disclosure

The authors made the software design decisions and wrote the initial code and paper. OpenAI Codex assisted with coding and larger refactors. The authors used large language models to refine the paper and align its description with the codebase; Codex using GPT-6 assisted with the revisions in this submission. Earlier drafting and editing also used Google Gemini, OpenAI ChatGPT, and Anthropic Claude, and GitHub Copilot and Claude Code assisted with code and tests. The authors are responsible for reviewing and validating all AI-assisted material.

# Acknowledgements

This work was partly funded by the Slovenian Research Agency under the projects: P2-0103, PR-12394 and GC-0002 (Large Language Models for Digital Humanities). This work was also partially supported by the European Union's Horizon Europe research and innovation program under grant agreement No. 101214398 (ELLIOT). Views and opinions expressed are, however, those of the author(s) only and do not necessarily reflect those of the European Union or the European Commission. Neither the European Union nor the European Commission can be held responsible for them. Furthermore, the authors thank the py3plex user and contributor community for feedback that has helped improve the library.

# References
