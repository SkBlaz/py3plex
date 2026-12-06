"""
Type aliases for py3plex core data structures.

This module defines common type aliases used throughout the library for
better type safety and documentation.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Callable, Dict, Hashable, Iterator, List, Literal, Optional, Protocol, Tuple, TypeVar, Union, overload

import networkx as nx
from py3plex._numeric_types import SparseMatrix

# Basic node and layer identifiers
Node = Hashable  # Any hashable object can be a node identifier
LayerId = Hashable  # Any hashable object can be a layer identifier
NodeReplica = Tuple[Node, LayerId]
Weight = float  # Edge weight
_Function = TypeVar("_Function", bound=Callable[..., Any])
_Class = TypeVar("_Class", bound=type)


class FunctionContractFactory(Protocol):
    """Contract factory retaining the decorated function's signature."""

    def __call__(self, *args: Any, **kwargs: Any) -> Callable[[_Function], _Function]: ...


class ClassContractFactory(Protocol):
    """Invariant factory retaining the decorated class's type."""

    def __call__(self, *args: Any, **kwargs: Any) -> Callable[[_Class], _Class]: ...

if TYPE_CHECKING:
    from typing_extensions import TypeVar as TypeVarWithDefault

    NodeId = TypeVarWithDefault("NodeId", bound=Hashable, default=Hashable)
else:
    NodeId = TypeVar("NodeId", bound=Hashable)

# Edge representations
# EdgeTuple format: (node1, layer1, node2, layer2, weight)
EdgeTuple = Tuple[Node, LayerId, Node, LayerId, Weight]

# EdgeDict format: dictionary with source, target, type information
EdgeDict = Dict[str, Any]

# NodeDict format: dictionary with source and type information
NodeDict = Dict[str, Any]

# Network data structures
if TYPE_CHECKING:
    LayerGraph = nx.Graph[NodeId, Dict[str, object], Dict[str, object]]
    CoreNetwork = Union[LayerGraph[NodeId], SparseMatrix]
else:
    class LayerGraph(Protocol[NodeId]):
        """Runtime structural spelling of the parameterized graph alias."""

        nodes: object
        edges: object
        degree: object
        graph: object

        def __iter__(self) -> Iterator[NodeId]: ...

        def neighbors(self, node: NodeId) -> Iterator[NodeId]: ...

        def is_directed(self) -> bool: ...

        def is_multigraph(self) -> bool: ...

    CoreNetwork = Union[LayerGraph[NodeId], SparseMatrix]

NodeWithData = Tuple[NodeId, Dict[str, object]]
EdgeWithoutData = Union[Tuple[NodeId, NodeId], Tuple[NodeId, NodeId, Hashable]]
EdgeWithData = Union[
    Tuple[NodeId, NodeId, Dict[str, object]],
    Tuple[NodeId, NodeId, Hashable, Dict[str, object]],
]


class GraphProvider(Protocol[NodeId]):
    """Network storage exposed to analysis operators."""

    @property
    def core_network(self) -> Optional[CoreNetwork[NodeId]]: ...


class QueryableNetwork(GraphProvider[NodeId], Protocol[NodeId]):
    """Graph-backed network exposing the DSL's node and edge iterators."""

    def get_nodes(self) -> Iterator[NodeId]: ...

    @overload
    def get_edges(self, *, data: Literal[False] = False) -> Iterator[EdgeWithoutData[NodeId]]: ...

    @overload
    def get_edges(self, *, data: Literal[True]) -> Iterator[EdgeWithData[NodeId]]: ...


NetworkData = Dict[str, Any]  # Generic network data dictionary

# Position/coordinate types
Position = Tuple[float, float]  # 2D position (x, y)
LayoutDict = Dict[Node, Position]  # Node to position mapping

# Color types
Color = Union[str, Tuple[float, float, float], Tuple[float, float, float, float]]
ColorList = List[Color]

__all__ = [
    "Node",
    "NodeId",
    "LayerId",
    "NodeReplica",
    "Weight",
    "EdgeTuple",
    "EdgeDict",
    "NodeDict",
    "LayerGraph",
    "CoreNetwork",
    "GraphProvider",
    "QueryableNetwork",
    "FunctionContractFactory",
    "ClassContractFactory",
    "NodeWithData",
    "EdgeWithoutData",
    "EdgeWithData",
    "NetworkData",
    "Position",
    "LayoutDict",
    "Color",
    "ColorList",
]
