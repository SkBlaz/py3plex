Py3plex: Multilayer Network Analysis
*************************************

.. image:: ../example_images/py3plex_showcase.png
   :alt: Py3plex Visualization Showcase
   :align: center

.. image:: https://github.com/SkBlaz/py3plex/actions/workflows/tests.yml/badge.svg?branch=master&event=push
   :target: https://github.com/SkBlaz/py3plex/actions/workflows/tests.yml
   :alt: Tests

.. image:: https://github.com/SkBlaz/py3plex/actions/workflows/doc-coverage.yml/badge.svg
   :target: https://github.com/SkBlaz/py3plex/actions/workflows/doc-coverage.yml
   :alt: Documentation

----

py3plex analyzes and visualizes multilayer and multiplex networks in Python.

**Key features at a glance:**

* Multiplex and multilayer network structures
* SQL-like queries and a chainable Python query builder
* Multilayer statistics and centrality measures
* Community detection (Louvain, Infomap, multilayer modularity)
* Random walk algorithms (Node2Vec, DeepWalk) for embeddings
* Layer-aware visualizations
* Arrow/Parquet input and output
* NetworkX graph conversion

.. admonition:: DSL: Query Networks Like SQL
   :class: dsl-example

   Use SQL-like strings for simple queries or the fluent builder for grouping,
   uncertainty, and temporal analysis. Start with the runnable query below;
   see :doc:`user_guide/dsl` for the complete guide.

Quickstart
==========

Install py3plex, load a built-in dataset, and query high-degree node replicas.

Step 1 — Install

.. code-block:: bash

    pip install py3plex

Step 2 — Load and query

.. code-block:: python

    from py3plex.datasets import load_aarhus_cs
    from py3plex.dsl import Q

    network = load_aarhus_cs()
    result = (Q.nodes().where(degree__gt=5)
              .compute("degree_centrality")
              .summarize(mean_centrality="mean(degree_centrality)")
              .execute(network))
    result.show()

Degree counts connections across layers. The mean is over the matching node
replicas (physical node ID plus layer), not distinct physical nodes.
Continue with :doc:`getting_started/tutorial_10min`.

Start Here
==========

**New to py3plex?** Start with :doc:`getting_started/tutorial_10min` to move from basics to a full analysis in about 10 minutes.

**Already familiar with multilayer networks?** Jump to :doc:`how-to/run_community_detection` or browse :doc:`how-to/part_intro` for task-focused guides.

**Just need the API?** See :doc:`reference/api_index` or :doc:`reference/dsl_reference`.

**Want to understand the concepts?** Read :doc:`concepts/multilayer_networks_101` for the theory behind multilayer networks.

Documentation Structure
=======================

Use tutorials to learn, how-to guides to complete a task, concepts to understand
the network model, and reference pages to look up API details.

Part I: Overview
----------------

High-level introduction to py3plex and multilayer networks.

.. toctree::
   :maxdepth: 2
   :caption: Overview

   overview/part_intro
   overview/what_is_py3plex
   overview/key_use_cases
   overview/multilayer_in_2min

----

Part II: Getting Started (Tutorials)
-------------------------------------

Step-by-step tutorials for beginners. Start here if you're new to py3plex.

.. toctree::
   :maxdepth: 2
   :caption: Getting Started

   getting_started/part_intro
   getting_started/installation
   getting_started/tutorial_10min
   getting_started/common_issues
   tutorials/csv_loading
   tutorials/community_detection
   tutorials/multilayer_centrality
   tutorials/explainable_centrality
   tutorials/multilayer_modularity
   tutorials/network_decomposition
   tutorials/incidence_gadget_encoding
   tutorials/meta_flow_report
   tutorials/cli_usage
   tutorials/docker_usage

----

Part III: How-to Guides
------------------------

Task-oriented guides answering "How do I...?" questions.

.. toctree::
   :maxdepth: 2
   :caption: How-to Guides

   how-to/part_intro
   how-to/load_and_build_networks
   how-to/query_zoo
   how-to/compute_statistics
   how-to/run_community_detection
   how-to/simulate_dynamics
   how-to/run_random_walks
   how-to/export_serialize
   how-to/visualize_networks
   how-to/query_with_dsl
   how-to/query_with_patterns
   how-to/build_pipelines
   how-to/reproduce_workflows
   how-to/uncertainty_analysis
   how-to/graph_programs
   how-to/compat_conversions

----

Part IV: Concepts & Explanations
---------------------------------

Theoretical background and architectural explanations.

.. toctree::
   :maxdepth: 2
   :caption: Concepts & Explanations

   concepts/part_intro
   concepts/multilayer_networks_101
   concepts/py3plex_core_model
   concepts/design_principles
   concepts/algorithm_landscape

----

Part V: API & DSL Reference
----------------------------

Complete reference documentation for APIs and DSL syntax.

.. toctree::
   :maxdepth: 2
   :caption: API & DSL Reference

   reference/part_intro
   reference/algorithm_reference
   reference/dsl_reference
   reference/layer_set_algebra
   reference/uncertainty_first_statistics
   reference/api_index
   reference/configuration
   reference/compat
   reference/citation_and_acknowledgements
   reference/acknowledgements

----

Part VI: Examples, Recipes & Embeddings
----------------------------------------

Complete working examples, analysis recipes, and embedding workflows.

.. toctree::
   :maxdepth: 2
   :caption: Examples, Recipes & Embeddings

   examples/part_intro
   examples/index
   user_guide/part_intro
   user_guide/dsl
   user_guide/networks
   user_guide/graph_ops
   user_guide/io_and_formats
   user_guide/community_detection
   user_guide/multilayer_dynamics
   user_guide/statistics
   user_guide/visualization
   user_guide/random_walks_embeddings
   user_guide/recipes_and_workflows
   user_guide/case_studies

----

Part VII: Project Info
-----------------------

Project information, contributing guidelines, and citations.

.. toctree::
   :maxdepth: 2
   :caption: Project Info

   project/part_intro
   project/changelog
   project/roadmap
   project/contributing
   project/benchmarking
   project/citing

----

Additional Sections
-------------------

.. toctree::
   :maxdepth: 1
   :caption: Deployment & GUI

   deployment/part_intro
   deployment/cli_and_docker
   deployment/cli_usage
   deployment/performance_scalability
   gui/part_intro
   gui/gui_user_guide
   gui/gui_architecture
   gui/gui_api_reference
   gui/gui_deployment
   gui/gui_testing

.. toctree::
   :maxdepth: 1
   :caption: Developer Docs

   dev/part_intro
   dev/development_guide
   dev/code_architecture
   dev/contributing
   dev/repo_layout
   dev/flaky_tests_guide

.. toctree::
   :maxdepth: 1
   :hidden:
   :caption: Additional & Legacy Guides

   advanced_multilayer_metrics
   algorithm_guide
   architecture
   basic_usage_analysis
   basic_usage_analysis_multiplex
   citation
   acknowledgements
   contributing
   core
   dependencies_guide
   development
   io_serialization
   multilayer_centrality_matrix_functions
   multilayer_concepts
   networkx_interop
   plugin_system
   r_interop
   ricci_curvature
   ricci_visualization
   sir_epidemic_simulator
   statistical_comparison
   supra
   visualization_guide

Citation
========

If you use py3plex in your research, please cite:

.. code-block:: bibtex

    @Article{Skrlj2019,
      author={Skrlj, Blaz and Kralj, Jan and Lavrac, Nada},
      title={Py3plex toolkit for visualization and analysis of multilayer networks},
      journal={Applied Network Science},
      year={2019},
      volume={4},
      number={1},
      pages={94},
      doi={10.1007/s41109-019-0203-7}
    }

Indices and Tables
==================

* :ref:`genindex`
* :ref:`modindex`
* :ref:`search`
