API Documentation
=================

Index of public py3plex modules organized by functional area. Select any module to view its classes, functions, type signatures, and source links.

For guides and examples, see :doc:`algorithm_reference` and :doc:`dsl_reference`.

Core Data Structures, I/O & Utilities
-------------------------------------

.. autosummary::
   :toctree: generated/

   py3plex.core.multinet
   py3plex.core.parsers
   py3plex.core.converters
   py3plex.core.random_generators
   py3plex.core.supporting
   py3plex.core.nx_compat
   py3plex.multinet.aggregation
   py3plex.io.schema
   py3plex.io.api
   py3plex.cli
   py3plex.config
   py3plex.utils
   py3plex.exceptions
   py3plex.validation
   py3plex.profiling
   py3plex.logging_config

DSL, Link Prediction & Uncertainty
----------------------------------

.. autosummary::
   :toctree: generated/

   py3plex.dsl
   py3plex.dsl.predictive
   py3plex.uncertainty
   py3plex.uncertainty.types
   py3plex.uncertainty.context
   py3plex.uncertainty.estimation

Algorithms
----------

Community Detection
~~~~~~~~~~~~~~~~~~~

.. autosummary::
   :toctree: generated/

   py3plex.algorithms.community_detection.community_wrapper
   py3plex.algorithms.community_detection.multilayer_modularity
   py3plex.algorithms.community_detection.community_louvain
   py3plex.algorithms.community_detection.community_measures
   py3plex.algorithms.community_detection.multilayer_benchmark
   py3plex.algorithms.community_detection.NoRC
   py3plex.algorithms.community_detection.community_ranking
   py3plex.algorithms.community_detection.label_propagation

Centrality, Ranking & Multilayer Algorithms
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

.. autosummary::
   :toctree: generated/

   py3plex.algorithms.multilayer_algorithms.centrality
   py3plex.algorithms.centrality_toolkit
   py3plex.algorithms.multilayer_algorithms.multixrank
   py3plex.algorithms.multilayer_algorithms.entanglement
   py3plex.algorithms.multilayer_algorithms.supra_matrix_function_centrality
   py3plex.algorithms.multicentrality
   py3plex.algorithms.temporal.centrality
   py3plex.algorithms.node_ranking
   py3plex.algorithms.node_ranking.node_ranking
   py3plex.algorithms.network_classification
   py3plex.algorithms.network_classification.label_propagation

Statistics, Comparison & Random Generators
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

.. autosummary::
   :toctree: generated/

   py3plex.algorithms.statistics.multilayer_statistics
   py3plex.algorithms.statistics.topology
   py3plex.algorithms.statistics.enrichment_modules
   py3plex.algorithms.statistics.correlation_networks
   py3plex.algorithms.statistics.basic_statistics
   py3plex.algorithms.statistics.bayesiantests
   py3plex.algorithms.statistics.stats_comparison
   py3plex.algorithms.statistics.powerlaw
   py3plex.algorithms.advanced_random_generators
   py3plex.comparison.metrics
   py3plex.comparison.executor

Random Walks, Embeddings & Rule Learning
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

.. autosummary::
   :toctree: generated/

   py3plex.algorithms.general.walkers
   py3plex.algorithms.general.benchmark_classification
   py3plex.ml.embedding.base
   py3plex.ml.embedding.trainer
   py3plex.ml.embedding.node2vec
   py3plex.ml.embedding.deepwalk
   py3plex.ml.embedding.netmf
   py3plex.ml.embedding.line
   py3plex.ml.embedding.metapath2vec
   py3plex.ml.embedding.multiplex
   py3plex.ml.embedding.evaluation
   py3plex.ml.embedding.similarity
   py3plex.wrappers.train_node2vec_embedding
   py3plex.wrappers.benchmark_nodes
   py3plex.core.HINMINE.decomposition
   py3plex.core.HINMINE.IO
   py3plex.core.HINMINE.dataStructures
   py3plex.algorithms.hedwig
   py3plex.algorithms.hedwig.core.example
   py3plex.algorithms.hedwig.core.predicate
   py3plex.algorithms.hedwig.core.rule
   py3plex.algorithms.hedwig.core.converters
   py3plex.algorithms.hedwig.core.kb
   py3plex.algorithms.hedwig.core.settings
   py3plex.algorithms.hedwig.learners.learner
   py3plex.algorithms.hedwig.learners.bottomup
   py3plex.algorithms.hedwig.learners.optimal
   py3plex.algorithms.hedwig.stats.scorefunctions
   py3plex.algorithms.hedwig.stats.validate

Visualization
-------------

.. autosummary::
   :toctree: generated/

   py3plex.visualization.multilayer
   py3plex.visualization.drawing_machinery
   py3plex.visualization.colors
   py3plex.visualization.layout_algorithms
   py3plex.visualization.bezier
   py3plex.visualization.benchmark_visualizations
   py3plex.visualization.sankey
   py3plex.visualization.fa2.forceatlas2
   py3plex.visualization.fa2.fa2util
   py3plex.visualization.embedding_visualization.embedding_visualization
