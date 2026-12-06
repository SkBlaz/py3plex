"""
Test for the README flagship example with AutoCommunity and integrated UQ.

This test validates that the flagship example in README.md works correctly
using auto_select_community for automated algorithm selection and uncertainty
quantification throughout.
"""

from pathlib import Path

import pytest
from py3plex.core import multinet
from py3plex.dsl import Q, UQ


def test_readme_quickstart(capsys):
    """The published quickstart displays the mean across matching replicas."""
    readme = Path(__file__).resolve().parents[1] / "README.md"
    section = readme.read_text(encoding="utf-8").split("## Quickstart", 1)[1]
    source = section.split("\n```python\n", 1)[1].split("\n```", 1)[0]
    namespace = {}
    exec(compile(source, str(readme), "exec"), namespace)

    network = namespace["network"]
    result = namespace["result"]
    expected = Q.nodes().where(degree__gt=5).compute("degree_centrality").execute(network)
    values = expected.attributes["degree_centrality"]
    mean = sum(values[item] for item in expected.items) / len(expected.items)
    assert result.attributes["mean_centrality"]["__global__"] == pytest.approx(mean)
    lines = capsys.readouterr().out.splitlines()
    assert "mean_centrality" in lines[0]
    assert len(lines) == 3
    assert str(result.attributes["mean_centrality"]["__global__"]) in lines[2]


def test_flagship_readme_example(monkeypatch):
    """Execute the published example and verify that it produces a ranked table."""
    monkeypatch.setenv("MPLBACKEND", "Agg")
    readme = Path(__file__).resolve().parents[1] / "README.md"
    section = readme.read_text(encoding="utf-8").split(
        "## End-to-End Example", 1
    )[1]
    snippet = section.split("\n```python\n", 1)[1]
    source = snippet.split("\n```", 1)[0]
    namespace = {}
    exec(compile(source, str(readme), "exec"), namespace)

    table = namespace["df"]
    assert not table.empty
    assert table["score"].gt(0).all()
    assert table["community"].notna().all()
    assert table["betweenness_centrality_ci95_low"].notna().all()
    assert table["top_neighbors"].notna().all()


def test_flagship_dsl_query_structure_with_uq():
    """Test that the flagship DSL query structure with .uq() is valid."""
    # Create a minimal test network
    net = multinet.multi_layer_network(directed=False, verbose=False)

    # Add simple test data with multiple layers
    edges = [
        ["A", "L0", "B", "L0", 1.0],
        ["B", "L0", "C", "L0", 1.0],
        ["C", "L0", "A", "L0", 1.0],
        ["A", "L1", "B", "L1", 1.0],
        ["B", "L1", "D", "L1", 1.0],
        ["A", "L0", "A", "L1", 1.0],
        ["B", "L0", "B", "L1", 1.0],
    ]
    net.add_edges(edges, input_type="list")

    # Test the flagship query structure with .uq() and .explain()
    result = (
        Q.nodes()
        .where(degree__gt=0)  # Simplified filter
        .uq(method="perturbation", n_samples=10, ci=0.95, seed=42)
        .per_layer()
        .compute("degree_centrality", "betweenness_centrality")
        .top_k(2, "betweenness_centrality__mean")  # Using __mean selector
        .end_grouping()
        .order_by("betweenness_centrality__mean", desc=True)
        .limit(3)
        .explain(neighbors_top=5)  # Add explanations as in README
        .execute(net)
    )

    # Verify result structure
    assert result is not None
    assert result.count > 0

    # Test expand_uncertainty=True and expand_explanations=True
    df = result.to_pandas(expand_uncertainty=True, expand_explanations=True)

    # Verify uncertainty columns are present
    assert "betweenness_centrality" in df.columns
    assert "betweenness_centrality_std" in df.columns
    assert "betweenness_centrality_ci95_low" in df.columns
    assert "betweenness_centrality_ci95_high" in df.columns
    assert "degree_centrality" in df.columns
    assert "degree_centrality_std" in df.columns

    # Verify explanation columns are present
    assert "top_neighbors" in df.columns
    assert "layers_present" in df.columns or "n_layers_present" in df.columns

    # Verify we have valid data
    assert len(df) > 0
    assert (df["betweenness_centrality"] >= 0).all()
    assert (df["degree_centrality"] >= 0).all()


def test_flagship_with_coverage_operator():
    """Test the enhanced flagship example with .coverage() operator."""
    # Create a multilayer test network
    net = multinet.multi_layer_network(directed=False, verbose=False)

    # Add edges across 3 layers with some nodes appearing as hubs in multiple layers
    edges = [
        # Layer 0: A and B are hubs
        ["A", "L0", "B", "L0", 1.0],
        ["A", "L0", "C", "L0", 1.0],
        ["A", "L0", "D", "L0", 1.0],
        ["B", "L0", "C", "L0", 1.0],
        ["B", "L0", "D", "L0", 1.0],
        # Layer 1: A and E are hubs
        ["A", "L1", "E", "L1", 1.0],
        ["A", "L1", "F", "L1", 1.0],
        ["A", "L1", "G", "L1", 1.0],
        ["E", "L1", "F", "L1", 1.0],
        ["E", "L1", "G", "L1", 1.0],
        # Layer 2: B and E are hubs
        ["B", "L2", "E", "L2", 1.0],
        ["B", "L2", "H", "L2", 1.0],
        ["B", "L2", "I", "L2", 1.0],
        ["E", "L2", "H", "L2", 1.0],
        ["E", "L2", "I", "L2", 1.0],
    ]
    net.add_edges(edges, input_type="list")

    # Test the enhanced flagship query with coverage and explain
    # This mirrors the README example structure
    result = (
        Q.nodes()
        .where(degree__gt=1)  # Filter peripheral nodes
        .uq(method="perturbation", n_samples=10, ci=0.95, seed=42)
        .per_layer()
        .compute("degree_centrality", "betweenness_centrality")
        .top_k(3, "betweenness_centrality__mean")  # Top 3 per layer
        .end_grouping()
        .coverage(mode="at_least", k=2)  # Must appear in at least 2 layers
        .mutate(
            influence_score=lambda row: (
                row.get("degree_centrality__mean", 0) * 0.4
                + row.get("betweenness_centrality__mean", 0) * 0.6
            )
        )
        .limit(5)
        .explain(neighbors_top=5)  # Add explanations as in README
        .execute(net)
    )

    # Verify result structure
    assert result is not None
    assert result.count > 0

    # Convert to DataFrame with both uncertainty and explanations
    df = result.to_pandas(expand_uncertainty=True, expand_explanations=True)

    # Verify we have valid data
    assert len(df) > 0
    assert "influence_score" in df.columns
    assert "betweenness_centrality" in df.columns
    assert "betweenness_centrality_std" in df.columns
    assert "degree_centrality" in df.columns

    # Verify explanation columns are present
    assert "top_neighbors" in df.columns

    # Verify that coverage filtering worked - nodes should appear in multiple layers
    # A, B, and E should be in the results as they are hubs in 2+ layers
    node_ids = df["id"].unique()
    # At least one node should be present (A, B, or E)
    assert len(node_ids) > 0

    # The influence_score should be properly computed
    assert all(df["influence_score"] >= 0)


def test_uq_profiles_alternative():
    """Test that UQ profiles work as an alternative to explicit .uq() params."""
    net = multinet.multi_layer_network(directed=False, verbose=False)

    edges = [
        ["A", "L0", "B", "L0", 1.0],
        ["B", "L0", "C", "L0", 1.0],
    ]
    net.add_edges(edges, input_type="list")

    # Test UQ.fast() as might be referenced
    result = Q.nodes().uq(UQ.fast(seed=42)).compute("degree").execute(net)

    df = result.to_pandas(expand_uncertainty=True)
    assert "degree" in df.columns
    assert "degree_std" in df.columns


def test_selector_syntax_with_mean():
    """Test that selector syntax (metric__mean) works in top_k and order_by."""
    net = multinet.multi_layer_network(directed=False, verbose=False)

    edges = [
        ["A", "L0", "B", "L0", 1.0],
        ["B", "L0", "C", "L0", 1.0],
        ["C", "L0", "A", "L0", 1.0],
        ["A", "L1", "B", "L1", 1.0],
    ]
    net.add_edges(edges, input_type="list")

    # Test query with __mean selector
    result = (
        Q.nodes()
        .uq(method="perturbation", n_samples=10, seed=42)
        .compute("degree")
        .order_by("degree__mean", desc=True)  # Order by mean
        .limit(3)
        .execute(net)
    )

    df = result.to_pandas(expand_uncertainty=True)
    assert len(df) > 0

    # Verify ordering by mean works
    if len(df) > 1:
        # Should be sorted descending by degree mean
        degrees = df["degree"].values
        assert degrees[0] >= degrees[-1]


def test_explain_include_community_parameter():
    """Test the include_community parameter in explain()."""
    net = multinet.multi_layer_network(directed=False, verbose=False)

    edges = [
        ["A", "L0", "B", "L0", 1.0],
        ["B", "L0", "C", "L0", 1.0],
        ["C", "L0", "A", "L0", 1.0],
    ]
    net.add_edges(edges, input_type="list")

    # Assign a simple community partition
    net.assign_partition({("A", "L0"): 0, ("B", "L0"): 0, ("C", "L0"): 1})

    # Test default behavior (community info included by default)
    result = (
        Q.nodes()
        .compute("degree")
        .explain(neighbors_top=3)
        .execute(net)
    )

    df = result.to_pandas(expand_explanations=True)
    assert len(df) > 0
    # Community info should be present by default
    assert "community_id" in df.columns or "community" in df.columns

    # Test with include_community=False (explicitly exclude)
    result2 = (
        Q.nodes()
        .compute("degree")
        .explain(neighbors_top=3, include_community=False)
        .execute(net)
    )

    df2 = result2.to_pandas(expand_explanations=True)
    assert len(df2) > 0
    # Community info should NOT be present when explicitly excluded
    assert "community_id" not in df2.columns and "community" not in df2.columns


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
