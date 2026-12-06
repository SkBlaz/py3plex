"""
Example-related classes.

@author: anze.vavpetic@ijs.si
"""
from typing import Dict, List, Optional, Union
from rdflib.term import Node
from py3plex._numeric_types import Score

ExampleScore = Union[Score, str]
PredicateLabel = Union[str, Node]


class Example:
    """
    Represents an example with its score, label, id and annotations.
    """

    ClassLabeled = "class"
    Ranked = "ranked"

    def __init__(
        self,
        id: int,
        label: str,
        score: ExampleScore,
        annotations: Optional[List[PredicateLabel]] = None,
        weights: Optional[Dict[PredicateLabel, float]] = None,
    ) -> None:
        if weights is None:
            weights = {}
        if annotations is None:
            annotations = []
        self.id = id
        self.label = label
        self.score = score
        if type(score) not in [str]:
            self.target_type = Example.Ranked
        else:
            self.target_type = Example.ClassLabeled
        self.annotations = annotations
        self.weights = weights

    @property
    def numeric_score(self) -> Score:
        if isinstance(self.score, str):
            raise TypeError("A class-labeled example has no numeric score")
        return self.score

    def __str__(self) -> str:
        if self.target_type == Example.Ranked:
            return "<id=%d, score=%.5f, label=%s>" % (self.id, self.numeric_score, self.label)
        else:
            return "<id=%d, class=%s, label=%s>" % (self.id, self.score, self.label)
