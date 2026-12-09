"""
DSL Semantics Equivalence Tests (Legacy DSL vs DSL v2).

Tests that the builder API and string DSL produce equivalent results
when expressing the same query.
"""

import pytest
from py3plex.core import multinet
from py3plex.dsl import Q, L, execute_query
from py3plex.dsl.executor import execute_ast


def create_test_network():
    """Create a small test network for equivalence testing."""
    network = multinet.multi_layer_network(directed=False)
    
    # Create a simple network with 5 nodes and 2 layers
    nodes = []
    for i in range(5):
        node_id = chr(ord('A') + i)  # A, B, C, D, E
        nodes.append({'source': node_id, 'type': 'social'})
        nodes.append({'source': node_id, 'type': 'work'})
    network.add_nodes(nodes)
    
    # Add edges to create known structure
    edges = [
        # Social layer: path graph A-B-C-D-E
        {'source': 'A', 'target': 'B', 'source_type': 'social', 'target_type': 'social'},
        {'source': 'B', 'target': 'C', 'source_type': 'social', 'target_type': 'social'},
        {'source': 'C', 'target': 'D', 'source_type': 'social', 'target_type': 'social'},
        {'source': 'D', 'target': 'E', 'source_type': 'social', 'target_type': 'social'},
        # Work layer: star graph with C at center
        {'source': 'C', 'target': 'A', 'source_type': 'work', 'target_type': 'work'},
        {'source': 'C', 'target': 'B', 'source_type': 'work', 'target_type': 'work'},
        {'source': 'C', 'target': 'D', 'source_type': 'work', 'target_type': 'work'},
        {'source': 'C', 'target': 'E', 'source_type': 'work', 'target_type': 'work'},
    ]
    network.add_edges(edges)
    
    return network


@pytest.mark.verification
@pytest.mark.fast
def test_layer_selection_equivalence():
    """
    Test that layer selection works the same in both DSLs.
    
    Query: SELECT nodes FROM layer="social"
    """
    network = create_test_network()
    
    # Legacy DSL
    legacy_result = execute_query(network, 'SELECT nodes FROM layer="social"')
    
    # DSL v2
    v2_query = Q.nodes().from_layers(L['social']).to_ast()
    v2_result = execute_ast(network, v2_query)
    
    # Both should return 5 nodes from social layer
    assert legacy_result["count"] == v2_result.count == 5
    expected = {(node, "social") for node in "ABCDE"}
    assert set(legacy_result["nodes"]) == set(v2_result.items) == expected


@pytest.mark.verification
@pytest.mark.fast
def test_degree_filter_equivalence():
    """
    Test that degree filtering works the same in both DSLs.
    
    Query: SELECT nodes WHERE degree > 2
    """
    network = create_test_network()
    
    # Legacy DSL
    legacy_result = execute_query(network, 'SELECT nodes WHERE degree > 2')
    
    # DSL v2
    v2_query = Q.nodes().where(degree__gt=2).to_ast()
    v2_result = execute_ast(network, v2_query)
    
    # Extract node sets (ignoring order)
    assert set(legacy_result["nodes"]) == set(v2_result.items) == {("C", "work")}


@pytest.mark.verification
@pytest.mark.fast
def test_compute_degree_equivalence():
    """
    Test that computing degree works the same in both DSLs.
    
    Query: SELECT nodes COMPUTE degree
    """
    network = create_test_network()
    
    # Legacy DSL
    legacy_result = execute_query(network, 'SELECT nodes COMPUTE degree')
    
    # DSL v2
    v2_query = Q.nodes().compute('degree').to_ast()
    v2_result = execute_ast(network, v2_query)
    
    # Same count
    assert legacy_result["count"] == v2_result.count == 10
    assert legacy_result["computed"]["degree"] == v2_result.attributes["degree"] == dict(
        network.core_network.degree()
    )


@pytest.mark.verification
@pytest.mark.fast
def test_combined_filter_and_compute_equivalence():
    """
    Test combined WHERE + COMPUTE equivalence.
    
    Query: SELECT nodes FROM layer="work" WHERE degree > 1 COMPUTE degree
    """
    network = create_test_network()
    
    # Legacy DSL
    legacy_result = execute_query(
        network,
        'SELECT nodes FROM layer="work" WHERE degree > 1 COMPUTE degree'
    )
    
    # DSL v2
    v2_query = (
        Q.nodes()
        .from_layers(L['work'])
        .where(degree__gt=1)
        .compute('degree')
        .to_ast()
    )
    v2_result = execute_ast(network, v2_query)
    
    assert legacy_result["nodes"] == v2_result.items == [("C", "work")]
    assert legacy_result["computed"]["degree"] == v2_result.attributes["degree"] == {
        ("C", "work"): 4
    }


@pytest.mark.verification
@pytest.mark.fast
def test_order_by_limit_equivalence():
    """
    Compare builder ORDER BY + LIMIT with a stable sort of legacy results.
    
    Query: SELECT nodes COMPUTE degree ORDER BY degree DESC LIMIT 3
    """
    network = create_test_network()
    
    # Legacy DSL
    legacy_result = execute_query(
        network,
        'SELECT nodes COMPUTE degree'
    )
    
    # DSL v2
    v2_query = (
        Q.nodes()
        .compute('degree')
        .order_by('degree', desc=True)
        .limit(3)
        .to_ast()
    )
    v2_result = execute_ast(network, v2_query)
    
    degrees = legacy_result["computed"]["degree"]
    expected = sorted(legacy_result["nodes"], key=degrees.__getitem__, reverse=True)[:3]
    assert v2_result.items == expected
    assert v2_result.to_pandas()["degree"].tolist() == [degrees[node] for node in expected]


@pytest.mark.verification
@pytest.mark.fast
def test_edge_query_equivalence():
    """
    Test that edge queries work the same in both DSLs.
    
    Query: SELECT edges FROM layer="social"
    """
    network = create_test_network()
    
    # Legacy DSL
    legacy_result = execute_query(network, 'SELECT edges FROM layer="social"')
    
    # DSL v2
    v2_query = Q.edges().from_layers(L['social']).to_ast()
    v2_result = execute_ast(network, v2_query)
    
    # Same count
    assert legacy_result["count"] == v2_result.count == 4
    expected = {frozenset(((u, "social"), (v, "social"))) for u, v in zip("ABCD", "BCDE")}
    for edges in (legacy_result["edges"], v2_result.items):
        assert {frozenset((u, v)) for u, v, _ in edges} == expected


@pytest.mark.verification
@pytest.mark.fast
def test_empty_result_equivalence():
    """
    Test that queries returning no results behave identically.
    
    Query: SELECT nodes WHERE degree > 100  (impossible condition)
    """
    network = create_test_network()
    
    # Legacy DSL
    legacy_result = execute_query(network, 'SELECT nodes WHERE degree > 100')
    
    # DSL v2
    v2_query = Q.nodes().where(degree__gt=100).to_ast()
    v2_result = execute_ast(network, v2_query)
    
    # Both should be empty
    assert legacy_result["count"] == 0, "Legacy result should be empty"
    assert v2_result.count == 0, "V2 result should be empty"
    assert legacy_result["nodes"] == [], "Legacy items should be empty"
    assert len(v2_result.items) == 0, "V2 items should be empty"


@pytest.mark.verification
@pytest.mark.fast
def test_multiple_layers_equivalence():
    """
    Test querying multiple layers produces same results.
    
    Query: SELECT nodes FROM layer IN ("social", "work")
    """
    network = create_test_network()
    
    # DSL v2 (legacy doesn't support IN syntax easily, so test v2 behavior)
    v2_query = Q.nodes().from_layers(['social', 'work']).to_ast()
    v2_result = execute_ast(network, v2_query)
    
    # Should return all 10 nodes (5 nodes x 2 layers)
    assert v2_result.count == 10, "Should return all nodes from both layers"
    
    # Verify both layers are present
    df = v2_result.to_pandas()
    layers = set(df['layer'])
    assert layers == {'social', 'work'}, "Both layers should be present"
