# set of parsers used in Py3plex.

import glob
import csv
import base64
import gzip
import itertools
import json
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

import networkx as nx
import numpy as np
import pandas as pd
import scipy.io

from py3plex.logging_config import get_logger

from .nx_compat import nx_from_scipy_sparse_matrix, nx_read_gpickle, nx_write_gpickle
from .supporting import add_mpx_edges
from .types import FunctionContractFactory, _Function

# Optional formal verification support
try:
    from icontract import ensure as _icontract_ensure, require as _icontract_require

    ICONTRACT_AVAILABLE = True
except ImportError:
    # Create no-op decorators when icontract is not available
    def _require(*args: object, **kwargs: object) -> Callable[[_Function], _Function]:
        def decorator(func: _Function) -> _Function:
            return func

        return decorator

    def _ensure(*args: object, **kwargs: object) -> Callable[[_Function], _Function]:
        def decorator(func: _Function) -> _Function:
            return func

        return decorator

    ICONTRACT_AVAILABLE = False

if ICONTRACT_AVAILABLE:
    require: FunctionContractFactory = _icontract_require
    ensure: FunctionContractFactory = _icontract_ensure
else:
    require = _require
    ensure = _ensure

logger = get_logger(__name__)


@require(
    lambda file_name: isinstance(file_name, str) and len(file_name) > 0,
    "file_name must be a non-empty string",
)
@ensure(lambda result: result[0] is not None, "result graph must not be None")
@ensure(
    lambda result: isinstance(result[0], (nx.MultiGraph, nx.MultiDiGraph)),
    "result must be a MultiGraph or MultiDiGraph",
)
def parse_gml(
    file_name: str, directed: bool
) -> Tuple[Union[nx.MultiGraph, nx.MultiDiGraph], None]:
    """
    Parse a GML network, preserving isolated nodes, attributes and edge keys.

    Args:
        file_name: Path to GML file
        directed: Whether to create directed graph

    Returns:
        Tuple of (multigraph, possible labels)

    Contracts:
        - Precondition: file_name must be a non-empty string
        - Postcondition: result graph is not None
        - Postcondition: result is a MultiGraph or MultiDiGraph
    """

    H = nx.read_gml(file_name)

    # Relabel the whole graph so isolated replicas, metadata and parallel-edge
    # keys survive the conversion to py3plex's (node, layer) representation.
    node_mapping = {node: (node, data["type"]) for node, data in H.nodes(data=True)}
    relabeled = nx.relabel_nodes(H, node_mapping, copy=True)
    A = nx.MultiDiGraph(relabeled) if directed else nx.MultiGraph(relabeled)

    return (A, None)


def parse_graphml(
    file_name: str, directed: bool
) -> Tuple[Union[nx.MultiGraph, nx.MultiDiGraph], None]:
    """Read GraphML, using node ``type`` attributes as replica layers.

    Nodes without a type use the GraphML node default, or ``generic`` if no
    default is declared. Preserve isolated nodes, graph/node/edge attributes
    and serialized edge IDs as multigraph keys. Direction conversion follows
    NetworkX semantics, as with gpickle loading.
    """
    graph = nx.read_graphml(file_name, force_multigraph=True)
    default_layer = graph.graph.get("node_default", {}).get("type", "generic")
    mapping = {
        node: (node, data.get("type", default_layer))
        for node, data in graph.nodes(data=True)
    }
    graph = nx.relabel_nodes(graph, mapping, copy=True)
    graph = nx.MultiDiGraph(graph) if directed else nx.MultiGraph(graph)
    return graph, None


@require(lambda nx_object: nx_object is not None, "nx_object must not be None")
@require(
    lambda nx_object: isinstance(nx_object, nx.Graph),
    "nx_object must be a NetworkX graph",
)
@ensure(lambda result: result[0] is not None, "result graph must not be None")
def parse_nx(nx_object: nx.Graph, directed: bool) -> Tuple[nx.Graph, None]:
    """
    Core parser for networkx objects.

    Args:
        nx_object: A networkx graph
        directed: Requested graph direction. If it differs from the input,
            convert using NetworkX semantics while preserving multigraph keys
            and attributes. Matching inputs are returned unchanged.

    Returns:
        Tuple of (graph, None)

    Contracts:
        - Precondition: nx_object must not be None
        - Precondition: nx_object must be a NetworkX graph
        - Postcondition: result graph is not None
    """

    if nx_object.is_directed() != directed:
        nx_object = nx_object.to_directed() if directed else nx_object.to_undirected()
    return (nx_object, None)


@require(
    lambda file_name: isinstance(file_name, str) and len(file_name) > 0,
    "file_name must be a non-empty string",
)
@ensure(lambda result: result[0] is not None, "network must not be None")
def parse_matrix(file_name: str, directed: bool) -> Tuple[Any, Any]:
    """
    Parser for matrices.

    Args:
        file_name: Path to .mat file
        directed: Whether the graph is directed

    Returns:
        Tuple of (network, group) from the .mat file

    Contracts:
        - Precondition: file_name must be a non-empty string
        - Postcondition: network must not be None
    """

    mat = scipy.io.loadmat(file_name)
    return (mat["network"], mat["group"])


def parse_matrix_to_nx(file_name: str, directed: bool) -> Union[nx.Graph, nx.DiGraph]:
    """
    Parser for matrices to NetworkX graph.

    Args:
        file_name: Path to .mat file
        directed: Whether to create directed graph

    Returns:
        NetworkX Graph or DiGraph
    """

    mat = scipy.io.loadmat(file_name)
    if directed:
        create_using = nx.DiGraph()

    else:
        create_using = nx.Graph()

    G = nx_from_scipy_sparse_matrix(mat["network"], create_using=create_using)

    # Relabel the weighted graph instead of reconstructing bare edges, which
    # would discard the adjacency values stored in the weight attribute.
    G_final = nx.relabel_nodes(G, {n: (n, "generic") for n in G}, copy=True)

    return (G_final, None)


@require(
    lambda file_name: isinstance(file_name, str) and len(file_name) > 0,
    "file_name must be a non-empty string",
)
@ensure(lambda result: result[0] is not None, "result graph must not be None")
@ensure(
    lambda result: isinstance(result[0], (nx.MultiGraph, nx.MultiDiGraph)),
    "result must be a MultiGraph or MultiDiGraph",
)
def parse_gpickle(
    file_name: str, directed: bool = False, layer_separator: Optional[str] = None
) -> Tuple[Union[nx.MultiGraph, nx.MultiDiGraph], None]:
    """
    A parser for generic Gpickle as stored by Py3plex.

    Args:
        file_name: Path to gpickle file
        directed: Whether to create directed graph
        layer_separator: Optional separator for layer parsing

    Contracts:
        - Precondition: file_name must be a non-empty string
        - Postcondition: result graph is not None
        - Postcondition: result is a MultiGraph or MultiDiGraph
    """

    logger.info("Parsing gpickle..")
    if directed:
        A = nx.MultiDiGraph()
    else:
        A = nx.MultiGraph()

    G = nx_read_gpickle(file_name)

    if layer_separator is not None:
        node_mapping = {}
        for node in G.nodes():
            try:
                layer, node_id = node.split(layer_separator)
                node_mapping[node] = (node_id, layer)
            except (ValueError, AttributeError):
                pass
        # Relabel the serialized graph instead of rebuilding bare edges: this
        # retains isolated nodes, graph/node/edge attributes and parallel keys.
        relabeled = nx.relabel_nodes(G.subgraph(node_mapping), node_mapping, copy=True)
        A = nx.MultiDiGraph(relabeled) if directed else nx.MultiGraph(relabeled)
    else:
        if not G.is_multigraph() or G.is_directed() != directed:
            A = nx.MultiDiGraph(G) if directed else nx.MultiGraph(G)
        else:
            A = G

    todrop = []
    for node in A.nodes(data=True):
        if "labels" in node[1]:
            if node[1]["labels"] == "":
                todrop.append(node[0])
    A.remove_nodes_from(todrop)
    return (A, None)


def parse_gpickle_biomine(
    file_name: str, directed: bool
) -> Tuple[Union[nx.MultiGraph, nx.MultiDiGraph], None]:
    """
    Gpickle parser for biomine graphs
    Args:
        file_name: Path to gpickle containing BioMine data
        directed: Whether to create directed graph
    """

    # convert the biomine
    input_graph = nx_read_gpickle(file_name)

    if directed:
        G = nx.MultiDiGraph()
    else:
        G = nx.MultiGraph()

    for edge in input_graph.edges(data=True):

        l1, n1 = edge[0].split("_")[:2]
        l2, n2 = edge[1].split("_")[:2]
        G.add_edge((n1, l1), (n2, l2), type=edge[2]["key"])

    return (G, None)


def parse_detangler_json(
    file_path: str, directed: bool = False
) -> Tuple[Union[nx.MultiGraph, nx.MultiDiGraph], None]:
    """
    Parser for generic Detangler files
    Args:
        file_path: Path to Detangler JSON file
        directed: Whether to create directed graph
    """

    if directed:
        G = nx.MultiDiGraph()
    else:
        G = nx.MultiGraph()

    with open(file_path) as f:
        graph = json.load(f)

    id2n = {}
    for n in graph["nodes"]:
        id2n[n["id"]] = n
        layers = n["descriptors"].split(";")
        node = n["label"]
        for l in layers:
            G.add_node((node, l))
        for c in itertools.combinations(layers, 2):
            G.add_edge((node, c[0]), (node, c[1]))

    for e in graph["links"]:
        s = id2n[e["source"]]["label"]
        t = id2n[e["target"]]["label"]
        layers = e["descriptors"].split(";")
        for l in layers:
            G.add_edge((s, l), (t, l))

    return (G, None)


def _parse_csv_edgelist(
    input_name: str, directed: bool, multigraph: bool
) -> Tuple[nx.Graph, None]:
    """Read headered CSV edge lists, preserving endpoint layers and attributes."""
    graph_type = (nx.MultiDiGraph if directed else nx.MultiGraph) if multigraph else (nx.DiGraph if directed else nx.Graph)
    graph = graph_type()
    opener = gzip.open if str(input_name).endswith(".gz") else open
    with opener(input_name, "rt", encoding="utf-8-sig", newline="") as stream:
        sample = stream.read(4096)
        stream.seek(0)
        try:
            delimiter = csv.Sniffer().sniff(sample, delimiters=",;\t").delimiter
        except csv.Error:
            delimiter = ","
        reader = csv.reader(stream, delimiter=delimiter)
        fields = next(reader, [])
        if len(fields) != len(set(fields)):
            raise ValueError(f"{input_name}: duplicate CSV column names")
        def column(names: Tuple[str, ...]) -> Optional[str]:
            return next((name for name in names if name in fields), None)
        source = column(("src", "source", "from", "node1"))
        target = column(("dst", "destination", "to", "target", "node2"))
        source_layer = column(("src_layer", "source_layer", "layer1", "layer"))
        target_layer = column(("dst_layer", "destination_layer", "target_layer", "layer2", "layer"))
        if source is None or target is None:
            raise ValueError(f"{input_name}: CSV requires source and target columns (or src and dst)")
        if (source_layer is None) != (target_layer is None):
            raise ValueError(f"{input_name}: provide both endpoint layer columns, or one shared layer column")
        endpoint_columns = {source, target, source_layer, target_layer}
        source_index, target_index = fields.index(source), fields.index(target)
        first_layer = fields.index(source_layer) if source_layer else None
        second_layer = fields.index(target_layer) if target_layer else None
        required = [source_index, target_index]
        if source_layer:
            required.extend((first_layer, second_layer))
        extra = [(index, name) for index, name in enumerate(fields)
                 if name not in endpoint_columns]
        nodes, edges = {}, []

        def flush():
            graph.add_nodes_from(nodes.items())
            if multigraph:
                from .nx_compat import _add_multiedges
                _add_multiedges(graph, edges)
            else:
                graph.add_edges_from(edges)
            nodes.clear()
            edges.clear()

        for row in reader:
            if not row:
                continue
            line = reader.line_num
            if len(row) != len(fields):
                raise ValueError(f"{input_name}:{line}: CSV row does not match the header")
            if any(not row[index].strip() for index in required):
                raise ValueError(f"{input_name}:{line}: node and layer IDs must not be empty")
            first = (row[source_index].strip(), row[first_layer].strip() if source_layer else "null")
            second = (row[target_index].strip(), row[second_layer].strip() if target_layer else "null")
            attrs = {name: row[index] for index, name in extra}
            try:
                attrs["weight"] = float(attrs.get("weight") or 1.0)
            except ValueError as exc:
                raise ValueError(f"{input_name}:{line}: weight must be numeric") from exc
            nodes[first] = {"type": first[1]}
            nodes[second] = {"type": second[1]}
            if multigraph:
                edges.append((first, second, attrs.pop("key", None), attrs))
            else:
                edges.append((first, second, attrs))
            if len(edges) == 1024:
                flush()
        flush()
    return graph, None


def parse_multi_edgelist(
    input_name: str, directed: bool
) -> Tuple[Union[nx.MultiGraph, nx.MultiDiGraph], None]:
    """
    A generic multiedgelist parser
    n l n l w
    Args:
        input_name: Path to text file containing multiedges
        directed: Whether to create directed graph
    """

    if str(input_name).lower().endswith((".csv", ".csv.gz")):
        return _parse_csv_edgelist(input_name, directed, multigraph=True)

    if directed:
        G = nx.MultiDiGraph()
    else:
        G = nx.MultiGraph()
    with open(input_name) as IN:
        for line in IN:
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue

            parts = stripped.split()

            if len(parts) == 5:
                node_first, layer_first, node_second, layer_second, weight = parts

            elif len(parts) == 4:
                node_first, layer_first, node_second, layer_second = parts
                weight = "1"
            else:
                continue

            weight = float(weight)

            if layer_first == layer_second and node_first == node_second:

                # first case
                G.add_node((node_first, layer_first), type=layer_first)
                G.add_edge(
                    (node_first, layer_first), (node_first, layer_first), weight=weight
                )
            elif layer_first == layer_second and node_first != node_second:

                # second case
                G.add_node((node_first, layer_first), type=layer_first)
                G.add_node((node_second, layer_second), type=layer_first)
                G.add_edge(
                    (node_first, layer_first),
                    (node_second, layer_second),
                    weight=weight,
                )
            else:
                # default case
                G.add_node((node_first, layer_first), type=layer_first)
                G.add_node((node_second, layer_second), type=layer_second)
                G.add_edge(
                    (node_first, layer_first),
                    (node_second, layer_second),
                    weight=weight,
                )

    return (G, None)


def parse_simple_edgelist(
    input_name: str, directed: bool
) -> Tuple[Union[nx.Graph, nx.DiGraph], None]:
    """
    Read simple or multilayer edge-list rows.

    Accepts ``node1 node2 [weight]`` (using the ``null`` layer) and
    ``node1 layer1 node2 layer2 [weight]``, as written by save_edgelist.
    Missing weights default to 1.0.

    Args:
        input_name: Path to text file
        directed: Whether to create directed graph
    """

    if str(input_name).lower().endswith((".csv", ".csv.gz")):
        return _parse_csv_edgelist(input_name, directed, multigraph=False)

    if directed:
        G = nx.DiGraph()

    else:
        G = nx.Graph()

    if ".gz" in input_name:
        handle = gzip.open(input_name, "rt")

    else:
        handle = open(input_name)

    with handle as IN:
        for line in IN:
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue

            parts = stripped.split()
            if len(parts) in (2, 3):
                node_first_str, node_second_str = parts[:2]
                layer_first = layer_second = "null"
                if len(parts) == 3 and parts[2].startswith("@json:"):
                    edge_attributes = json.loads(
                        base64.urlsafe_b64decode(parts[2][6:].encode("ascii"))
                    )
                else:
                    edge_attributes = {"weight": 1.0}
                    if len(parts) == 3:
                        edge_attributes["weight"] = float(parts[2])
            elif len(parts) in (4, 5):
                node_first_str, layer_first, node_second_str, layer_second = parts[:4]
                if len(parts) == 5 and parts[4].startswith("@json:"):
                    edge_attributes = json.loads(
                        base64.urlsafe_b64decode(parts[4][6:].encode("ascii"))
                    )
                else:
                    edge_attributes = {"weight": 1.0}
                    if len(parts) == 5:
                        edge_attributes["weight"] = float(parts[4])
            else:
                continue

            node_first = (node_first_str, layer_first)
            node_second = (node_second_str, layer_second)

            G.add_node(node_first, type=layer_first)
            G.add_node(node_second, type=layer_second)

            G.add_edge(node_first, node_second, **edge_attributes)

    return (G, None)


def parse_edgelist_multi_types(
    input_name: str, directed: bool
) -> Tuple[Union[nx.MultiGraph, nx.MultiDiGraph], None]:
    """Parse an edgelist file with multiple edge types.

    Reads a text file where each line represents an edge, optionally with weights
    and edge types. Lines starting with '#' are treated as comments.

    File Format:
        node1 node2 [weight] [edge_type]

        Lines starting with '#' are ignored (comments)

    Args:
        input_name: Path to edgelist file
        directed: Whether to create a directed graph

    Returns:
        Tuple[Union[nx.MultiGraph, nx.MultiDiGraph], None]:
            (parsed_graph, None for labels)

    Notes:
        - All nodes are assigned to a "null" layer
        - Default weight is 1 if not specified
        - Edge type is optional (4th column)
        - Handles both 2-column (node pairs) and 3+ column formats

    Examples:
        >>> # File content:
        >>> # A B 1.0 friendship
        >>> # B C 2.0 collaboration
        >>> graph, _ = parse_edgelist_multi_types('edges.txt', directed=False)  # doctest: +SKIP
    """
    if directed:
        G = nx.MultiDiGraph()

    else:
        G = nx.MultiGraph()

    with open(input_name) as IN:
        for line in IN:
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue

            parts = stripped.split()
            if len(parts) >= 4:
                node_first, node_second, weight, edge_type = parts[:4]
            elif len(parts) == 3:
                node_first, node_second, weight = parts
                edge_type = None
            elif len(parts) == 2:
                node_first, node_second = parts
                weight = "1"
                edge_type = None
            else:
                continue

            G.add_node((node_first, "null"), type="null")
            G.add_node((node_second, "null"), type="null")
            G.add_edge(
                (node_first, "null"),
                (node_second, "null"),
                weight=weight,
                type=edge_type,
            )
    return (G, None)


def parse_spin_edgelist(input_name: str, directed: bool) -> Tuple[nx.Graph, None]:
    """Parse SPIN format edgelist file.

    SPIN format includes node pairs with edge tags and optional weights.

    File Format:
        node1 node2 tag [weight]

        Each line: source_node target_node edge_tag [optional_weight]

    Args:
        input_name: Path to SPIN edgelist file
        directed: Whether to create a directed graph

    Returns:
        Tuple[nx.Graph, None]: (parsed_graph, None for labels)

    Notes:
        - Edge tag is stored in edge 'type' attribute
        - Default weight is 1 if not specified (4th column)

    Examples:
        >>> # File content:
        >>> # A B protein_interaction 0.95
        >>> # B C gene_regulation 0.80
        >>> graph, _ = parse_spin_edgelist('spin_edges.txt', directed=False)  # doctest: +SKIP
    """

    G = nx.DiGraph() if directed else nx.Graph()
    with open(input_name) as IN:
        for line in IN:
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue

            parts = stripped.split()
            if len(parts) < 3:
                continue

            node_first = parts[0]
            node_second = parts[1]
            tag = parts[2]
            if len(parts) >= 4:
                weight = parts[3]
            else:
                weight = "1"

            G.add_node(node_first)
            G.add_node(node_second)
            G.add_edge(node_first, node_second, weight=weight, type=tag)

    return (G, None)


def parse_embedding(input_name: str) -> Tuple[np.ndarray, np.ndarray]:
    """
    Loader for generic embedding as outputted by GenSim

    Args:
        input_name: Path to embedding file

    Returns:
        Tuple of (embedding matrix, embedding indices)
    """

    embedding_matrix: List[List[str]] = []
    embedding_indices: List[str] = []
    with open(input_name) as IN:
        for line in IN:
            parts = line.strip().split()
            if not parts:
                continue
            if not embedding_matrix and len(parts) == 2:
                # Word2vec text files may start with a (count, dimensions)
                # header. Do not treat every two-column row as a header: that
                # is also the valid representation of 1D embeddings.
                try:
                    int(parts[0])
                    int(parts[1])
                except ValueError:
                    pass
                else:
                    continue
            embedding_matrix.append(parts[1:])
            embedding_indices.append(parts[0])
    embedding_matrix_np = np.asarray(embedding_matrix)
    embedding_indices_np = np.array(embedding_indices)
    return (embedding_matrix_np, embedding_indices_np)


def parse_multiedge_tuple_list(
    network: list, directed: bool
) -> Tuple[Union[nx.MultiGraph, nx.MultiDiGraph], None]:
    """
    Parse a list of edge tuples into a multilayer network.

    Args:
        network: List of edge tuples (node_first, node_second, layer_first, layer_second, weight)
        directed: Whether to create directed graph
    """
    if directed:
        G = nx.MultiDiGraph()

    else:
        G = nx.MultiGraph()
    for _edgetuple in network:
        #        ((str(node_first_names[enx]),str(layer_names[enx])),(str(node_second_names[enx]),str(layer_names[enx])))

        node_first, node_second, layer_first, layer_second, weight = _edgetuple

        G.add_node((node_first, layer_first))
        G.add_node((node_second, layer_second))
        G.add_edge(
            (node_first, layer_first), (node_second, layer_second), weight=weight
        )

        # G.add_node(node_first,type=layer_first)
        # G.add_node(node_second,type=layer_second)
        # G.add_edge(node_first,node_second,weight=weight)

    return (G, None)


def parse_multiplex_edges(
    input_name: str, directed: bool
) -> Tuple[Union[nx.MultiGraph, nx.MultiDiGraph], None]:
    """Parse a multiplex edgelist file where each line specifies layer and edge.

    File Format:
        layer node1 node2 [weight]

        Each line: layer_id source_node target_node [optional_weight]

    Args:
        input_name: Path to multiplex edgelist file
        directed: Whether to create a directed graph

    Returns:
        Tuple[Union[nx.MultiGraph, nx.MultiDiGraph], None]:
            (parsed_graph, None for labels)

    Notes:
        - Each edge belongs to a specific layer (first column)
        - Nodes are represented as (node_id, layer) tuples
        - Default weight is 1 if not specified
        - All edges have type='default' attribute
        - Automatically couples nodes across layers for multiplex structure

    Examples:
        >>> # File content:
        >>> # layer1 A B 1.5
        >>> # layer2 A B 2.0
        >>> # layer1 B C 1.0
        >>> graph, _ = parse_multiplex_edges('multiplex.txt', directed=False)  # doctest: +SKIP
        >>> # Creates nodes: (A, layer1), (A, layer2), (B, layer1), etc.
    """

    if directed:
        G = nx.MultiDiGraph()

    else:
        G = nx.MultiGraph()

    unique_layers = set()
    with open(input_name) as ef:
        for line in ef:
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue

            parts = stripped.split()
            if len(parts) < 3:
                continue

            node_first = str(parts[1])
            node_second = str(parts[2])
            layer = parts[0]
            if len(parts) >= 4:
                weight = parts[3]
            else:
                weight = "1"
            G.add_node((node_first, str(layer)))
            G.add_node((node_second, str(layer)))
            unique_layers.add(str(layer[0]))
            G.add_edge(
                (node_first, str(layer)),
                (node_second, str(layer)),
                weight=float(weight),
                type="default",
            )

    return (G, None)


def parse_multiplex_folder(
    input_folder: str, directed: bool
) -> Tuple[Union[nx.MultiGraph, nx.MultiDiGraph], None, pd.DataFrame]:
    """Parse a folder containing multiplex network files.

    Expects a folder with specific file formats for edges, layers, and optional activity.

    Expected Files:
        - \*.edges: Edge information (format: layer_id node1 node2 weight)
        - layers.txt: Layer definitions (format: layer_id layer_name)
        - activity.txt: Optional temporal activity (format: node1 node2 timestamp layer_name)

    Args:
        input_folder: Path to folder containing multiplex network files
        directed: Whether to create a directed graph

    Returns:
        Tuple containing:
            - Union[nx.MultiGraph, nx.MultiDiGraph]: Parsed multilayer graph
            - None: Placeholder for labels (not used)
            - pd.DataFrame: Time series activity data (empty if no activity.txt)

    Notes:
        - Uses glob to find files with specific extensions
        - Layer mapping is built from layers.txt
        - Activity data is optional and returned as pandas DataFrame
        - Nodes are represented as (node_id, layer_id) tuples

    Examples:
        >>> # Folder structure:
        >>> # my_network/
        >>> #   network.edges
        >>> #   layers.txt
        >>> #   activity.txt (optional)
        >>> graph, _, activity_df = parse_multiplex_folder('my_network/', directed=False)
    """

    # 16 17 1377438155 RT -> activity n1 n2 time label
    # 1 RT -> layer name
    # 1 61450 1252 1 -> layer n1 n2 w
    # 9 9 node id, lab

    names = glob.glob(input_folder + "/*")
    edges_file = [x for x in names if ".edges" in x]
    activity_file = [x for x in names if "activity.txt" in x]
    time_series_tuples = None
    layer_file = [x for x in names if "layers.txt" in x]
    layer_dict = {}
    for lx in layer_file:
        with open(lx) as lf:
            for line in lf:
                stripped = line.strip()
                if not stripped or stripped.startswith("#"):
                    continue
                parts = stripped.split()
                if len(parts) < 2:
                    continue
                lid, lname = parts[:2]
                layer_dict[lname] = lid

    if len(activity_file) >= 1:
        time_series_tuples = []  # defaultdict(list)
        for ac in activity_file:
            with open(ac) as acf:
                for line in acf:
                    stripped = line.strip()
                    if not stripped or stripped.startswith("#"):
                        continue
                    parts = stripped.split()
                    if len(parts) < 4:
                        continue
                    n1, n2, timestamp, layer_name = parts[:4]
                    time_series_tuples.append(
                        {
                            "node_first": n1,
                            "node_second": n2,
                            "layer": layer_dict[layer_name],
                            "timestamp": timestamp,
                        }
                    )
        time_series_tuples = pd.DataFrame(time_series_tuples)
    else:
        time_series_tuples = pd.DataFrame()

    #    nodes_file = [x for x in names if "nodes.txt" in x]

    if directed:
        G = nx.MultiDiGraph()

    else:
        G = nx.MultiGraph()

    for edgefile in edges_file:
        with open(edgefile) as ef:
            for line in ef:
                stripped = line.strip()
                if not stripped or stripped.startswith("#"):
                    continue
                parts = stripped.split()
                if len(parts) < 3:
                    continue
                node_first = parts[1]
                node_second = parts[2]
                layer = parts[0]
                weight = parts[3] if len(parts) >= 4 else "1"
                G.add_node((node_first, str(layer)))
                G.add_node((node_second, str(layer)))
                G.add_edge(
                    (node_first, str(layer)),
                    (node_second, str(layer)),
                    key="default",
                    weight=weight,
                    type="default",
                )

    return (G, None, time_series_tuples)


# main parser method
def parse_network(
    input_name: Union[str, Any],
    f_type: str = "gml",
    directed: bool = False,
    label_delimiter: Optional[str] = None,
    network_type: str = "multilayer",
) -> Tuple[Any, Any, Any]:
    """
    A wrapper method for available parsers!

    Args:
        input_name: Path to network file or network object
        f_type: Type of file format to parse
        directed: Whether to create directed graph
        label_delimiter: Optional delimiter for labels
        network_type: Type of network (multilayer or multiplex)

    Returns:
        Tuple of (parsed_network, labels, time_series)
    """

    supported_types = {
        "gml",
        "graphml",
        "nx",
        "multiplex_folder",
        "sparse",
        "sparse_network",
        "gpickle_biomine",
        "gpickle",
        "multiedgelist",
        "detangler_json",
        "edgelist",
        "edgelist_spin",
        "edgelist_with_edge_types",
        "multiedge_tuple_list",
        "multiplex_edges",
    }
    if f_type not in supported_types:
        raise ValueError(
            f"Unsupported network format {f_type!r}. "
            f"Supported formats: {', '.join(sorted(supported_types))}"
        )

    time_series = None
    if f_type == "gml":
        parsed_network, labels = parse_gml(input_name, directed)

    elif f_type == "graphml":
        parsed_network, labels = parse_graphml(input_name, directed)

    elif f_type == "nx":
        parsed_network, labels = parse_nx(input_name, directed)

    elif f_type == "multiplex_folder":
        parsed_network, labels, time_series = parse_multiplex_folder(
            input_name, directed
        )

    elif f_type == "sparse":
        parsed_network, labels = parse_matrix(input_name, directed)

    elif f_type == "sparse_network":
        parsed_network, labels = parse_matrix_to_nx(input_name, directed)

    elif f_type == "gpickle_biomine":
        parsed_network, labels = parse_gpickle_biomine(input_name, directed)

    elif f_type == "gpickle":
        parsed_network, labels = parse_gpickle(input_name, directed)

    elif f_type == "multiedgelist":
        parsed_network, labels = parse_multi_edgelist(input_name, directed)

    elif f_type == "detangler_json":
        parsed_network, labels = parse_detangler_json(input_name, directed)

    elif f_type == "edgelist":
        parsed_network, labels = parse_simple_edgelist(input_name, directed)

    elif f_type == "edgelist_spin":
        parsed_network, labels = parse_spin_edgelist(input_name, directed)

    elif f_type == "edgelist_with_edge_types":
        parsed_network, labels = parse_edgelist_multi_types(input_name, directed)

    elif f_type == "multiedge_tuple_list":
        parsed_network, labels = parse_multiedge_tuple_list(input_name, directed)  # type: ignore[arg-type]

    elif f_type == "multiplex_edges":
        parsed_network, labels = parse_multiplex_edges(input_name, directed)

    if network_type == "multilayer":
        return (parsed_network, labels, time_series)

    elif network_type == "multiplex":
        multiplex_graph = add_mpx_edges(parsed_network)
        return (multiplex_graph, labels, time_series)

    else:
        raise Exception("Please, specify heterogeneous network type.")


def load_edge_activity_raw(activity_file: str, layer_mappings: dict) -> pd.DataFrame:
    """
    Basic parser for loading generic activity files. Here, temporal edges are given as tuples -> this can be easily transformed for example into a pandas dataframe!

    Args:
        activity_file: Path to activity file
        layer_mappings: Dictionary mapping layer names to IDs

    Returns:
        DataFrame with edge activity data
    """

    time_series_tuples = []
    with open(activity_file, "r+") as acf:
        for line in acf:
            n1, n2, timestamp, layer_name = line.strip().split(" ")

            time_series_tuples.append(
                {
                    "node_first": n1,
                    "node_second": n2,
                    "layer_name": layer_mappings[layer_name],
                    "timestamp": timestamp,
                }
            )
    outframe = pd.DataFrame(time_series_tuples)
    return outframe


def load_edge_activity_file(
    fname: str, layer_mapping: Optional[str] = None
) -> pd.DataFrame:

    # Example edge looks like this: 11 11 1375695069 RE

    if layer_mapping is not None:
        lmap = {}
        with open(layer_mapping) as lm:
            for line in lm:
                code, name = line.strip().split()
                lmap[name] = code

    outframe = pd.DataFrame()
    data = []
    with open(fname) as fn:
        for line in fn:
            node1, node2, timestamp, layer = line.strip().split()
            if layer_mapping is not None:
                layer = lmap[layer]
            data.append(
                {
                    "node_first": node1,
                    "node_second": node2,
                    "layer": layer,
                    "timestamp": timestamp,
                }
            )
    outframe = outframe.from_dict(data)
    return outframe


def load_temporal_edge_information(
    input_network: str, input_type: str, layer_mapping: Optional[str] = None
) -> Optional[pd.DataFrame]:

    if input_type == "edge_activity":
        return load_edge_activity_file(input_network, layer_mapping=layer_mapping)
    else:
        return None


def save_gpickle(input_network: Any, output_file: str) -> None:
    nx_write_gpickle(input_network, output_file)


def save_multiedgelist(
    input_network: Any,
    output_file: str,
    attributes: bool = False,
    encode_with_ints: bool = False,
) -> Union[Tuple[Dict[Any, str], Dict[Any, str]], None]:
    """
    Save multiedgelist -- as n1, l1, n2, l2, w

    Returns:
        When encode_with_ints is True, returns tuple of (node_encodings, type_encodings)
        Otherwise returns None
    """

    if encode_with_ints:

        unique_nodes = {n[0] for n in input_network.nodes()}
        unique_node_types = {n[1] for n in input_network.nodes()}
        node_encodings = {real: str(enc) for enc, real in enumerate(unique_nodes)}
        type_encodings = {real: str(enc) for enc, real in enumerate(unique_node_types)}
        with open(output_file, "w+") as fh:
            for edge in input_network.edges(data=True):
                n1, l1 = edge[0]
                n2, l2 = edge[1]
                fh.write(
                    "\t".join(
                        [
                            node_encodings[n1],
                            type_encodings[l1],
                            node_encodings[n2],
                            type_encodings[l2],
                            str(edge[2].get("weight", 1)),
                        ]
                    )
                    + "\n"
                )

        return (node_encodings, type_encodings)

    else:
        with open(output_file, "w+") as fh:
            for edge in input_network.edges(data=True):
                n1, l1 = edge[0]
                n2, l2 = edge[1]
                fh.write("\t".join(map(str, [n1, l1, n2, l2, edge[2].get("weight", 1)])) + "\n")
        return None


def save_edgelist(
    input_network: nx.Graph, output_file: str, attributes: bool = False
) -> None:
    """Save network to edgelist format.

    For multilayer networks (where nodes are tuples of (node_id, layer)),
    saves in format: node1 layer1 node2 layer2

    For regular networks, saves in format: node1 node2
    """
    # Handle case where network is None or empty
    if input_network is None or input_network.number_of_nodes() == 0:
        # Just create an empty file
        with open(output_file, "w") as fh:
            pass
        logger.info("Finished writing the network..")
        return

    # Check if this is a multilayer network by examining node structure
    is_multilayer = False
    sample_node = next(iter(input_network.nodes()))
    # Multilayer nodes are tuples of (node_id, layer)
    is_multilayer = isinstance(sample_node, tuple) and len(sample_node) == 2

    with open(output_file, "w") as fh:
        if is_multilayer:
            # Save in multilayer format: node1 layer1 node2 layer2 (space-separated)
            for edge in input_network.edges(data=attributes):
                n1, l1 = edge[0]
                n2, l2 = edge[1]
                suffix = (
                    " "
                    + "@json:"
                    + base64.urlsafe_b64encode(
                        json.dumps(
                            edge[2], separators=(",", ":"), sort_keys=True
                        ).encode("utf-8")
                    ).decode("ascii")
                    if attributes
                    else ""
                )
                fh.write(f"{n1} {l1} {n2} {l2}{suffix}\n")
        else:
            # For regular networks, convert to integers as before
            input_network = nx.convert_node_labels_to_integers(
                input_network, first_label=0, ordering="default", label_attribute=None
            )
            # Save in simple format: node1 node2
            for edge in input_network.edges(data=attributes):
                suffix = (
                    " "
                    + "@json:"
                    + base64.urlsafe_b64encode(
                        json.dumps(
                            edge[2], separators=(",", ":"), sort_keys=True
                        ).encode("utf-8")
                    ).decode("ascii")
                    if attributes
                    else ""
                )
                fh.write(f"{edge[0]} {edge[1]}{suffix}\n")

    logger.info("Finished writing the network..")


if __name__ == "__main__":
    logger.info("Testing parser")
    #    print (nx.info(parse_gml("../../datasets/imdb_gml.gml",f_type="gml",directed=False)))
    #    print (nx.info(parse_network("../../datasets/epigenetics.gpickle",f_type="gpickle_biomine",directed=False)))
    # print (nx.info(parse_network("../../datasets/multiedgelist.txt",f_type="multiedgelist",directed=False)))

    parse_embedding("../../datasets/karate.emb")
