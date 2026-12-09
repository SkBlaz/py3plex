Quick Start Tutorial
====================

Load a dataset, build a two-layer network, and detect communities.
Install py3plex first; each example below can then be run in a Python session.

.. admonition::  Executable Examples
   :class: tip

   Clone the repository first (the example scripts are not installed by pip).
   All examples are in the ``examples/getting_started/`` directory and can be run directly:
   
   .. code-block:: bash

       python examples/getting_started/01_basic_query.py
       python examples/getting_started/tutorial_10min.py
       python examples/getting_started/02_community_detection.py

**You will learn:**

* Load and query multilayer networks
* Create networks from scratch
* Detect communities across layers

Installation
------------

.. code-block:: bash

    python -m pip install py3plex

For Docker setup or optional dependencies, see :doc:`installation`.
Run inside a virtual environment to keep dependencies isolated.

----

Example 1: Load and Query
----------------------------------

Load a built-in dataset and run a simple query:

.. code-block:: python

    from py3plex.datasets import load_aarhus_cs
    from py3plex.dsl import Q

    network = load_aarhus_cs()
    result = (Q.nodes().where(degree__gt=5)
              .compute("degree_centrality")
              .summarize(mean_centrality="mean(degree_centrality)")
              .execute(network))
    result.show()

**Expected output (illustrative):**

.. code-block:: text

    item        mean_centrality
    ----------  -------------------
    __global__  0.05268010561166757

**What this does:**

* Loads the Aarhus CS multilayer social network (61 physical nodes, 5 layers)
* Filters node replicas with aggregate degree above five
* Computes aggregate degree centrality
* Displays one overall mean across the matching replicas, not distinct physical nodes

**Next:** See ``examples/network_analysis/`` for advanced DSL queries.

----

Example 2: Create a Network
----------------------------------

Create a simple multilayer network from scratch:

.. code-block:: python

    from py3plex.core.multinet import multi_layer_network

    network = multi_layer_network(directed=False)

    network.add_edges([
        {'source': 'Alice', 'target': 'Bob', 
         'source_type': 'social', 'target_type': 'social'},
        {'source': 'Bob', 'target': 'Charlie', 
         'source_type': 'social', 'target_type': 'social'},
        {'source': 'Alice', 'target': 'Charlie', 
         'source_type': 'social', 'target_type': 'social'},
        {'source': 'Alice', 'target': 'Bob', 
         'source_type': 'work', 'target_type': 'work'},
        {'source': 'Bob', 'target': 'David', 
         'source_type': 'work', 'target_type': 'work'},
    ])

    print(f"Node replicas: {len(list(network.get_nodes()))}")
    print(f"Edges: {len(list(network.get_edges()))}")
    print(f"Layers: {len(network.layers)}")

**What this does:**

* Creates an undirected multilayer network
* Adds edges in two layers: 'social' and 'work'
* Nodes are created automatically from edge definitions
* Displays basic network statistics

**Next:** See ``examples/getting_started/`` for more construction patterns.

----

Example 3: Detect Communities
-------------------------------------------

Run multilayer Louvain with a fixed seed:

.. code-block:: python

    from py3plex.datasets import load_aarhus_cs
    from py3plex.algorithms.community_detection.multilayer_modularity import (
        louvain_multilayer,
    )

    network = load_aarhus_cs()
    partition = louvain_multilayer(network, random_state=42)
    print(f"Communities: {len(set(partition.values()))}")
    print(list(partition.items())[:5])

``partition`` maps each node replica to a community label. The algorithm runs
across the network, so a community can contain replicas from different layers.
The seed makes repeated runs reproducible with the same library versions.

**Note:** Node IDs may be strings or numbers. Each partition key identifies a node replica as ``(node_id, layer)``.

**Next:** See :doc:`../how-to/run_community_detection` for algorithm choices
and partition quality measures.

----

Next Steps
----------

**Continue learning:**

1. **More Examples:** Explore ``examples/`` directory
2. **DSL Guide:** :doc:`../user_guide/dsl` - SQL-like queries
3. **Visualization:** :doc:`../user_guide/visualization` - Create plots
4. **Advanced Topics:** See the book (PDF) for case studies

See :doc:`../examples/index` for the complete examples catalog.

**Getting help:**

* :doc:`common_issues` - Troubleshooting guide
* `GitHub Issues <https://github.com/SkBlaz/py3plex/issues>`_ - Report bugs
