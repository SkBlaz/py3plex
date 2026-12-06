"""
Main learner class.

@author: anze.vavpetic@ijs.si
"""

from typing import Any, Iterable, Optional


class BottomUpLearner:
    """
    Bottom-up learner.
    """

    Similarity = "similarity"
    Improvement = "improvement"
    Default = "default"

    def __init__(
        self,
        kb: Any,
        n: Optional[int] = None,
        min_sup: int = 1,
        sim: float = 1,
        depth: int = 4,
        target: Any = None,
        use_negations: bool = False,
    ) -> None:
        self.kb = kb
        self.n = n  # Beam length
        self.min_sup = min_sup
        self.sim = sim
        self.extending = Learner.Improvement
        self.depth = depth  # Max number of conjunctions
        self.use_negations = use_negations

        if kb.is_discrete_target():
            self.target = list(self.kb.class_values)[0] if not target else target
        else:
            self.target = None

        self.pruned_subclasses = self._pruned_subclasses()
        self.pruned_superclasses_closure = self._pruned_superclasses()
        self.implicit_roots = self._implicit_roots()

    def _pruned_subclasses(self) -> dict[Any, Any]:
        def min_sup(pred):
            return self.kb.n_members(pred) >= self.min_sup

        pruned_subclasses = {}
        for pred in self.kb.predicates:
            subclasses = self.kb.get_subclasses(pred)
            pruned_subclasses[pred] = filter(min_sup, subclasses)

        return pruned_subclasses

    def _pruned_superclasses(self) -> dict[Any, Any]:
        def min_sup(pred):
            return self.kb.n_members(pred) >= self.min_sup

        pruned_superclasses = {}
        for pred in self.kb.predicates:
            superclasses = self.kb.super_classes(pred)
            pruned_superclasses[pred] = filter(min_sup, superclasses)

        return pruned_superclasses

    def _implicit_roots(self) -> set[Any]:
        implicit_roots = set()
        n_examples = self.kb.n_examples()
        for pred in self.kb.predicates:
            if self.kb.n_members(pred) == n_examples:
                implicit_roots.add(pred)

        return implicit_roots

    def get_subclasses(self, pred: Any) -> Iterable[Any]:
        return self.pruned_subclasses[pred.label]

    def get_superclasses(self, pred: Any) -> Iterable[Any]:
        return self.pruned_superclasses_closure[pred]

    def is_implicit_root(self, pred: Any) -> bool:
        return pred in self.implicit_roots

    def induce(self) -> None:
        """
        Induces rules for the given knowledge base.
        """

    def bottom_clause(self):
        pass
