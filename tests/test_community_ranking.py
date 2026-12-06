import sys
from types import SimpleNamespace

import networkx as nx
import numpy as np
import pytest

from py3plex.algorithms.community_detection.community_ranking import (
    create_tree,
    return_infomap_communities,
)


def test_create_tree_uses_zero_based_leaves_and_preserves_nested_merges():
    centers = np.array([[0.0], [1.0], [10.0]])
    tree = create_tree(centers)

    np.testing.assert_array_equal(tree[3]["children"], centers[:2])
    np.testing.assert_array_equal(tree[4]["children"][0], centers[2])
    assert tree[4]["children"][1] is tree[3]


def test_return_infomap_communities_imports_optional_dependency(monkeypatch):
    class FakeInfomap:
        def __init__(self, flags):
            assert flags == "--two-level --silent"
            self.edges = []
            self.num_top_modules = 2
            self.codelength = 1.0
            self.nodes = [
                SimpleNamespace(node_id=0, module_id=1),
                SimpleNamespace(node_id=1, module_id=1),
                SimpleNamespace(node_id=2, module_id=2),
            ]

        def add_link(self, source, target):
            self.edges.append((source, target))

        def run(self):
            assert self.edges == [(0, 1), (1, 2)]

    monkeypatch.setitem(sys.modules, "infomap", SimpleNamespace(Infomap=FakeInfomap))
    assert return_infomap_communities(nx.path_graph(3)) == [[0, 1], [2]]


def test_return_infomap_communities_missing_dependency(monkeypatch):
    monkeypatch.setitem(sys.modules, "infomap", None)
    with pytest.raises(ImportError, match=r"pip install py3plex\[infomap\]"):
        return_infomap_communities(nx.Graph())


def test_return_infomap_communities_real_dependency():
    pytest.importorskip("infomap")
    graph = nx.Graph([(0, 1), (2, 3)])
    communities = return_infomap_communities(graph)
    assert sorted(node for community in communities for node in community) == [0, 1, 2, 3]
