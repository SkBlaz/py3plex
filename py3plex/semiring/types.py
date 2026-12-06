"""Type definitions for semiring algebra.

This module provides type aliases and data structures for semiring operations.
"""

from typing import TYPE_CHECKING, Any, Callable, Dict, Generic, Hashable, List, Optional, Protocol, TypeVar
from dataclasses import dataclass, field


if TYPE_CHECKING:
    from typing_extensions import TypeVar as TypeVarWithDefault

    SemiringValue = TypeVarWithDefault("SemiringValue", default=object)
else:
    SemiringValue = TypeVar("SemiringValue")


# Type alias for edge lift functions
LiftFn = Callable[[Dict[str, Any]], SemiringValue]


class EdgeView(Protocol):
    """Protocol for edge-like objects in the network.
    
    An edge view provides access to edge attributes needed for semiring operations.
    """
    
    @property
    def source(self) -> Hashable:
        """Source node."""
        ...
    
    @property
    def target(self) -> Hashable:
        """Target node."""
        ...
    
    @property
    def attrs(self) -> Dict[str, Any]:
        """Edge attributes dictionary."""
        ...


@dataclass
class PathResult(Generic[SemiringValue]):
    """Result of a semiring path computation.
    
    Attributes:
        value: Semiring value (e.g., distance, boolean reachability)
        path: Optional path witness (list of nodes or edges)
        meta: Additional metadata (e.g., algorithm used, iterations)
    """
    value: SemiringValue
    path: Optional[List[Any]] = None
    meta: Dict[str, Any] = field(default_factory=dict)
