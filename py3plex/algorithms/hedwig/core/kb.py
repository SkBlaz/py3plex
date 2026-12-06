"""
Knowledge-base class.

@author: anze.vavpetic@ijs.si
"""
from __future__ import annotations

from collections import defaultdict
from typing import Callable, DefaultDict, Dict, Iterable, List, Literal, Optional, Set, Tuple, TYPE_CHECKING, Union, overload

from bitarray import bitarray
from rdflib import Graph, RDF, RDFS, URIRef

from .example import Example, ExampleScore, PredicateLabel
from py3plex._numeric_types import Score
from .helpers import avg, std, user_defined
from .predicate import UnaryPredicate
from .settings import EXAMPLE_SCHEMA, HEDWIG, logger

if TYPE_CHECKING:
    from .predicate import Predicate
    from .rule import Rule


class ExperimentKB:
    """
    The knowledge base for one specific experiment.
    """

    def __init__(
        self,
        triplets: Graph,
        score_fun: Callable[[Rule], Score],
        instances_as_leaves: bool = True,
    ) -> None:
        """
        Initialize the knowledge base with the given triplet graph.
        The target class is given with 'target_class' - this is the
        class to be described in the induction step.
        """
        self.instances_as_leaves = instances_as_leaves
        self.score_fun = score_fun
        self.sub_class_of: DefaultDict[PredicateLabel, List[PredicateLabel]] = defaultdict(list)
        self.super_class_of: DefaultDict[PredicateLabel, List[PredicateLabel]] = defaultdict(list)
        self.predicates: Set[PredicateLabel] = set()
        self.binary_predicates: Set[PredicateLabel] = set()
        self.class_values: Set[str] = set()
        self.annotation_name: DefaultDict[PredicateLabel, List[PredicateLabel]] = defaultdict(list)

        self.examples, all_annotations = self._build_examples(triplets)

        # Ranked or class-labeled data
        self.target_type = self.examples[0].target_type

        self._build_subclassof(triplets)
        self._calc_predicate_members(triplets)
        self._find_roots(all_annotations)
        self._calc_members_closure()
        self._calc_binary_members(triplets)
        self._propagate_annotation_names(triplets)

        # Statistics
        if self.target_type == Example.Ranked:
            self.mean = avg([ex.numeric_score for ex in self.examples])
            self.sd = std([ex.numeric_score for ex in self.examples])
        else:
            self.distribution: DefaultDict[ExampleScore, int] = defaultdict(int)
            for ex in self.examples:
                self.distribution[ex.score] += 1
            logger.debug(f"Class distribution: {str(self.distribution)}")

    def _build_examples(self, g: Graph) -> Tuple[List[Example], Set[PredicateLabel]]:
        g.parse(EXAMPLE_SCHEMA, format="n3")

        # Extract the available examples from the graph
        ex_subjects = g.subjects(predicate=RDF.type, object=HEDWIG.Example)
        self.examples_uris = list(ex_subjects)
        self.uri_to_idx: Dict[PredicateLabel, int] = {}

        all_annotations: Set[PredicateLabel] = set()
        examples: List[Example] = []
        for i, ex_uri in enumerate(self.examples_uris):

            # Query for annotation link objects
            annot_objects = g.objects(subject=ex_uri, predicate=HEDWIG.annotated_with)

            annotation_links = list(annot_objects)
            annotations: List[PredicateLabel] = []
            weights: Dict[PredicateLabel, float] = {}

            for link in annotation_links:

                # Query for annotation objects via this link
                annot_objects = g.objects(subject=link, predicate=HEDWIG.annotation)
                annotation = list(annot_objects)[0]

                # Query for weights on this link
                weight_objects = g.objects(subject=link, predicate=HEDWIG.weight)
                weights_list = list(weight_objects)

                if weights_list:
                    weights[annotation] = float(weights_list[0])

                annotations.append(annotation)

            all_annotations.update(annotations)

            # Scores
            score: ExampleScore
            score_list = list(g.objects(subject=ex_uri, predicate=HEDWIG.score))
            if score_list:
                score = float(score_list[0])
            else:
                # Classes
                score_list = list(
                    g.objects(subject=ex_uri, predicate=HEDWIG.class_label)
                )

                # If no scores or labels found at this stage
                if not score_list:
                    raise Exception(
                        "No example labels or scores found! Examples should be "
                        + f"instances of {HEDWIG.Example}, with {HEDWIG.score} or {HEDWIG.class_label} provided."
                    )

                score = str(score_list[0])
                self.class_values.add(score)

            self.uri_to_idx[ex_uri] = i

            examples.append(
                Example(i, str(ex_uri), score, annotations=annotations, weights=weights)
            )

        if not examples:
            raise Exception(
                "No examples provided! Examples should be "
                + f"instances of {HEDWIG.Example}."
            )

        return examples, all_annotations

    def _build_subclassof(self, g: Graph) -> None:

        for predicate in g.subjects(
            predicate=RDF.type, object=HEDWIG.GeneralizationPredicate
        ):
            for sub, obj in g.subject_objects(predicate=predicate):
                if user_defined(sub) and user_defined(obj):
                    self.add_sub_class(sub, obj)

        for predicate in g.subjects(
            predicate=RDF.type, object=HEDWIG.SpecializationPredicate
        ):
            for sub, obj in g.subject_objects(predicate=predicate):
                if user_defined(sub) and user_defined(obj):
                    # The subclass relation is reversed for predicates
                    # that specialize
                    self.add_sub_class(obj, sub)

        # Include the instances as predicates as well
        if self.instances_as_leaves:
            for sub, obj in g.subject_objects(predicate=RDF.type):
                if user_defined(sub) and user_defined(obj):
                    self.add_sub_class(sub, obj)

        # Find the user-defined object predicates defined between examples
        examples_as_domain = set(
            g.subjects(object=HEDWIG.Example, predicate=RDFS.domain)
        )

        examples_as_range = set(g.subjects(object=HEDWIG.Example, predicate=RDFS.range))

        for pred in examples_as_domain.intersection(examples_as_range):
            if user_defined(pred):
                self.binary_predicates.add(str(pred))

    def _calc_predicate_members(self, g: Graph) -> None:
        self.members: DefaultDict[PredicateLabel, Set[int]] = defaultdict(set)
        for ex in self.examples:
            for inst in ex.annotations:
                if self.instances_as_leaves:
                    self.members[inst].add(ex.id)
                else:
                    # Query for 'parents' of a given instance
                    inst_parents = list(
                        g.objects(subject=URIRef(inst), predicate=RDF.type)
                    )
                    inst_parents += list(
                        g.objects(subject=URIRef(inst), predicate=RDFS.subClassOf)
                    )
                    for obj in inst_parents:
                        self.members[str(obj)].add(ex.id)

    def _find_roots(self, all_annotations: Iterable[PredicateLabel]) -> None:
        roots = list(
            filter(lambda pred: not self.sub_class_of[pred], self.super_class_of.keys())
        )

        # Check for annotations not in the ontology to add them as roots
        for annotation in all_annotations:
            if annotation not in self.predicates:
                roots.append(annotation)
                logger.debug(
                    f"Adding leaf {annotation} as root, as it is not specified in the ontology"
                )

        logger.debug(f"Detected root nodes: {str(roots)}")

        # Add a dummy root
        self.dummy_root = "root"
        self.predicates.add(self.dummy_root)
        for root in roots:
            self.add_sub_class(root, self.dummy_root)

    def _calc_members_closure(self) -> None:
        self.sub_class_of_closure: DefaultDict[PredicateLabel, Set[PredicateLabel]] = defaultdict(set)
        for pred in self.super_class_of.keys():
            self.sub_class_of_closure[pred].update(self.sub_class_of[pred])

        # Calc the closure to get the members of the subClassOf hierarchy
        def closure(
            pred: PredicateLabel, lvl: int, visited: Optional[List[PredicateLabel]] = None
        ) -> Set[int]:

            if visited is None:
                visited = []
            if pred in visited:
                raise Exception(f"Cycle detected in the hierarchy at predicate {pred}!")

            children = self.super_class_of[pred]
            self.levels[lvl].add(pred)

            if children:
                mems = set()
                visited.append(pred)
                for child in children:
                    parent_closure = self.sub_class_of_closure[pred]
                    self.sub_class_of_closure[child].update(parent_closure)
                    mems.update(closure(child, lvl + 1, visited=visited))
                self.members[pred].update(mems)
                visited.remove(pred)

                return self.members[pred]
            else:
                return self.members[pred]

        # Level-wise predicates
        self.levels: DefaultDict[int, Set[PredicateLabel]] = defaultdict(set)

        # Run the closure from root
        closure(self.dummy_root, 0)

    def _calc_binary_members(self, g: Graph) -> None:
        self.binary_members: DefaultDict[PredicateLabel, Dict[int, List[int]]] = defaultdict(dict)
        self.reverse_binary_members: DefaultDict[PredicateLabel, Dict[int, List[int]]] = defaultdict(dict)

        for pred in self.binary_predicates:
            pairs = g.subject_objects(predicate=URIRef(pred))

            for pair in pairs:
                el1, el2 = self.uri_to_idx[pair[0]], self.uri_to_idx[pair[1]]
                if el1 in self.binary_members[pred]:
                    self.binary_members[pred][el1].append(el2)
                else:
                    self.binary_members[pred][el1] = [el2]

                # Add the reverse as well
                if el2 in self.reverse_binary_members[pred]:
                    self.reverse_binary_members[pred][el2].append(el1)
                else:
                    self.reverse_binary_members[pred][el2] = [el1]

        # Bitset of examples for input and output
        self.binary_domains: Dict[PredicateLabel, Tuple[bitarray, bitarray]] = {}
        for pred in self.binary_predicates:
            self.binary_domains[pred] = (
                self.indices_to_bits(self.binary_members[pred].keys()),
                self.indices_to_bits(self.reverse_binary_members[pred].keys()),
            )

        # Calc the corresponding bitsets
        self.bit_members: Dict[PredicateLabel, bitarray] = {}
        for pred in self.members.keys():
            self.bit_members[pred] = self.indices_to_bits(self.members[pred])

        self.bit_binary_members: DefaultDict[PredicateLabel, Dict[int, bitarray]] = defaultdict(dict)
        self.reverse_bit_binary_members: DefaultDict[PredicateLabel, Dict[int, bitarray]] = defaultdict(dict)

        for pred in self.binary_members.keys():

            for el in self.binary_members[pred].keys():
                indices = self.indices_to_bits(self.binary_members[pred][el])
                self.bit_binary_members[pred][el] = indices

            for el in self.reverse_binary_members[pred].keys():
                reverse_members = self.reverse_binary_members[pred][el]
                indices = self.indices_to_bits(reverse_members)
                self.reverse_bit_binary_members[pred][el] = indices

    def _propagate_annotation_names(self, g: Graph) -> None:

        # Query for annotation names
        for sub, obj in g.subject_objects(predicate=HEDWIG.annotation_name):
            sub, obj = sub, obj
            self.annotation_name[sub].append(obj)
            logger.debug(f"Annotation name root: {sub}, {obj}")

        # Propagate the annotation names to children
        annotation_name_roots = list(self.annotation_name.keys())
        for pred in self.predicates:
            for annotation_root in annotation_name_roots:
                if annotation_root in self.super_classes(pred):
                    name = self.annotation_name[annotation_root]
                    self.annotation_name[pred] = name

    def add_sub_class(self, sub: PredicateLabel, obj: PredicateLabel) -> None:
        """
        Adds the resource 'sub' as a subclass of 'obj'.
        """
        sub, obj = sub, obj

        self.predicates.update([sub, obj])
        if obj not in self.sub_class_of[sub]:
            self.sub_class_of[sub].append(obj)
        if sub not in self.super_class_of[obj]:
            self.super_class_of[obj].append(sub)

    def super_classes(self, pred: PredicateLabel) -> Set[PredicateLabel]:
        """
        Returns all super classes of pred (with transitivity).
        """
        return self.sub_class_of_closure[pred]

    def get_root(self) -> UnaryPredicate:
        """
        Root predicate, which covers all examples.
        """
        return UnaryPredicate(
            self.dummy_root, self.get_full_domain(), self, custom_var_name="X"
        )

    def get_subclasses(
        self, predicate: Union[PredicateLabel, UnaryPredicate], producer_pred: Optional[Predicate] = None
    ) -> List[PredicateLabel]:
        """
        Returns a list of subclasses (as predicate objects) for 'predicate'.
        """
        if isinstance(predicate, UnaryPredicate):
            return self.super_class_of[predicate.label]
        else:
            return self.super_class_of[predicate]

    def get_members(
        self, predicate: PredicateLabel, bit: bool = True
    ) -> Union[bitarray, Set[int], Dict[int, bitarray], Dict[int, List[int]]]:
        """
        Returns the examples for this predicate,
        either as a bitset or a set of ids.
        """
        members: Union[bitarray, Set[int], Dict[int, bitarray], Dict[int, List[int]]]
        if predicate in self.predicates:
            if bit:
                members = self.bit_members[predicate]
            else:
                members = self.members[predicate]
        else:
            if bit:
                members = self.bit_binary_members[predicate]
            else:
                members = self.binary_members[predicate]

        return members

    @overload
    def get_reverse_members(
        self, predicate: PredicateLabel, bit: Literal[True] = True
    ) -> Dict[int, bitarray]: ...

    @overload
    def get_reverse_members(
        self, predicate: PredicateLabel, bit: Literal[False]
    ) -> Dict[int, List[int]]: ...

    @overload
    def get_reverse_members(
        self, predicate: PredicateLabel, bit: bool
    ) -> Union[Dict[int, bitarray], Dict[int, List[int]]]: ...

    def get_reverse_members(
        self, predicate: PredicateLabel, bit: bool = True
    ) -> Union[Dict[int, bitarray], Dict[int, List[int]]]:
        """
        Returns the examples for this predicate,
        either as a bitset or a set of ids.
        """
        reverse_members: Union[Dict[int, bitarray], Dict[int, List[int]]]
        if bit:
            reverse_members = self.reverse_bit_binary_members[predicate]
        else:
            reverse_members = self.reverse_binary_members[predicate]

        return reverse_members

    def n_members(self, predicate: PredicateLabel) -> int:
        return self.get_members(predicate, bit=True).count()

    def get_domains(self, predicate: PredicateLabel) -> Tuple[bitarray, bitarray]:
        """
        Returns the bitsets for input and outputexamples
        of the binary predicate 'predicate'.
        """
        return self.binary_domains[predicate]

    def get_examples(self) -> List[Example]:
        """
        Returns all examples for this experiment.
        """
        return self.examples

    def n_examples(self) -> int:
        """
        Returns the number of examples.
        """
        return len(self.examples)

    def get_full_domain(self) -> bitarray:
        """
        Returns a bitset covering all examples.
        """
        return bitarray([True] * self.n_examples())

    def get_empty_domain(self) -> bitarray:
        """
        Returns a bitset covering no examples.
        """
        return bitarray([False] * self.n_examples())

    def get_score(self, ex_idx: int) -> ExampleScore:
        """
        Returns the score for example id 'ex_idx'.
        """
        return self.examples[ex_idx].score

    def bits_to_indices(self, bits: bitarray) -> Iterable[int]:
        """
        Converts the bitset to a set of indices.
        """
        return bits.search(bitarray([1]))

    def indices_to_bits(self, indices: Iterable[int]) -> bitarray:
        """
        Converts the indices to a bitset.
        """
        bits = self.get_empty_domain()
        for idx in indices:
            bits[idx] = True
        return bits

    def is_discrete_target(self) -> bool:
        return bool(self.class_values)
