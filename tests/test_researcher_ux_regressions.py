"""Researcher-facing regression contracts from feedback/FRICTION.md."""

import json
import logging
import sys
import warnings

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
import pytest

import py3plex
from py3plex import cli
from py3plex.core.multinet import multi_layer_network
from py3plex.dsl import L, Q
from py3plex.dsl.layers import LayerSet
from py3plex.dsl.warnings import (
    MultilayerSemanticWarning,
    suppress_warnings,
    warn_degree_ambiguity,
    warning_details,
)
from py3plex.dynamics.errors import SimulationConfigError
from py3plex.dynamics.result import SimulationResult
from py3plex.exceptions import AlgorithmError, Py3plexIOError
from py3plex.ml.embedding.netmf import NetMFEmbedding
from py3plex.workflows import WorkflowConfig, WorkflowRunner


@pytest.fixture
def network():
    net = multi_layer_network(directed=False, verbose=True)
    net.add_edges(
        [
            {
                "source": "A",
                "target": "B",
                "source_type": layer,
                "target_type": layer,
            }
            for layer in (0, "work")
        ]
    )
    net.add_nodes([{"source": "isolate", "type": 0}])
    return net


def simulate(net, layers=None):
    builder = (
        Q.dynamics("SIS", beta=0.3, mu=0.1)
        .seed_infections(0.5)
        .random_seed(42)
        .run(steps=8, replicates=3)
    )
    if layers is not None:
        builder.on_layers(layers)
    return builder.execute(net)


def test_dynamics_wildcard_matches_unfiltered_seeded_run(network):
    expected = simulate(network)
    actual = simulate(network, L["*"])
    np.testing.assert_array_equal(
        actual.data["prevalence"], expected.data["prevalence"]
    )
    assert actual.meta["network_nodes"] == 5
    assert actual.trajectories.shape == (24, 4)


@pytest.mark.parametrize(
    "layers,count",
    [
        (L["0"], 3),
        (L["*"] - L["work"], 3),
        (L["*"] & L["work"], 2),
        (L["0"] + L["work"], 5),
        (L["* - work"], 3),
        (LayerSet("*") - LayerSet("work"), 3),
    ],
)
def test_dynamics_layer_algebra_preserves_actual_layer_ids(network, layers, count):
    result = simulate(network, layers)
    assert result.meta["network_nodes"] == count
    assert result.data["prevalence"].shape == (3, 8)


def test_dynamics_unknown_layer_is_actionable(network):
    with pytest.raises(SimulationConfigError, match="Unknown layer.*Available layers"):
        simulate(network, L["missing"])


def test_empty_dynamics_trajectories_are_groupable(network):
    result = simulate(network, L["work"] - L["work"])
    assert result.trajectories.empty
    assert list(result.trajectories.groupby("replicate")) == []
    empty = SimulationResult(process_name="SIS", data={}, measures=[], meta={})
    assert empty.trajectories.columns.tolist() == [
        "replicate",
        "step",
        "infected",
        "susceptible",
    ]


def test_node_aggregates_export_group_labels_and_values(network):
    result = (
        Q.nodes()
        .per_layer()
        .compute("degree")
        .aggregate(mean_degree="mean(degree)", count="count()")
        .execute(network, progress=False)
    )
    frame = result.to_pandas()
    assert frame.columns.tolist() == ["layer", "mean_degree", "count"]
    assert frame.set_index("layer")["count"].to_dict() == {"0": 3, "work": 2}
    assert frame.set_index("layer")["mean_degree"]["0"] == pytest.approx(2 / 3)
    assert result.to_pandas(multiindex=True).index.name == "layer"
    assert result.to_pandas(include_grouping=False).columns.tolist() == [
        "mean_degree",
        "count",
    ]


def test_edge_and_empty_aggregates_export_group_columns(network):
    result = (
        Q.edges()
        .per_layer_pair()
        .aggregate(count="count()")
        .execute(network, progress=False)
    )
    assert result.to_pandas().to_dict("records") == [
        {"src_layer": "0", "dst_layer": "0", "count": 1},
        {"src_layer": "work", "dst_layer": "work", "count": 1},
    ]
    empty = (
        Q.nodes()
        .where(degree__gt=100)
        .per_layer()
        .aggregate(count="count()")
        .execute(network, progress=False)
        .to_pandas()
    )
    assert empty.empty
    assert empty.columns.tolist() == ["layer", "count"]
    ordinary = Q.nodes().execute(network, progress=False).to_pandas()
    assert set(zip(ordinary["id"], ordinary["layer"])) == set(network.get_nodes())


def test_basic_stats_is_structured_and_quiet(network, caplog):
    with caplog.at_level(logging.INFO):
        stats = network.basic_stats(display=False)
    assert not caplog.records
    assert stats["node_replica_count"] == 5
    assert stats["physical_node_count"] == 3
    assert stats["nodes_per_layer"] == {0: 3, "work": 2}
    assert stats["edge_count"] == 2
    assert stats["layer_count"] == 2


def test_basic_stats_target_and_mixed_layers(network, caplog):
    target = nx.DiGraph()
    target.add_nodes_from([("X", 0), ("X", "work")])
    with caplog.at_level(logging.INFO):
        stats = network.basic_stats(target)
    assert stats["node_replica_count"] == 2
    assert stats["physical_node_count"] == 1
    assert stats["directed"]
    assert "as node-layer tuples): 2" in caplog.text
    assert network.basic_stats(nx.DiGraph(), display=False)["directed"]


def test_quiet_plotting_saves_an_image(network, tmp_path, capsys, caplog):
    capsys.readouterr()
    with caplog.at_level(logging.INFO):
        network.visualize_network(verbose=False, show=False)
        path = tmp_path / "network.png"
        plt.savefig(path)
        plt.close("all")
    captured = capsys.readouterr()
    assert not captured.out
    assert not captured.err
    assert not caplog.records
    assert path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")


def test_netmf_dimension_alias_produces_identical_embeddings(network):
    canonical = NetMFEmbedding(dimensions=2, seed=42).fit_transform(network)
    alias = NetMFEmbedding(dim=2, seed=42).fit_transform(network)
    np.testing.assert_array_equal(alias.to_numpy(), canonical.to_numpy())
    with pytest.raises(ValueError, match="must agree"):
        NetMFEmbedding(dimensions=2, dim=3)


def test_semantic_warnings_are_concise_detailed_or_suppressed():
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", MultilayerSemanticWarning)
        warn_degree_ambiguity()
        with warning_details():
            warn_degree_ambiguity()
        warn_degree_ambiguity()
        with suppress_warnings("degree_ambiguity"):
            warn_degree_ambiguity()
    assert len(caught) == 3
    assert "\n" not in str(caught[0].message)
    assert "kind='intra'" in str(caught[0].message)
    assert "\n" in str(caught[1].message)
    assert str(caught[0].message) == str(caught[2].message)


def workflow_config(tmp_path):
    return {
        "name": "Research batch",
        "datasets": [
            {
                "name": "net",
                "type": "generate",
                "generator": "random",
                "parameters": {"nodes": 4, "layers": 1, "probability": 0.5, "seed": 42},
            }
        ],
        "operations": [
            {
                "type": "centrality",
                "dataset": "net",
                "parameters": {"measure": "missing"},
            },
            {
                "type": "centrality",
                "dataset": "net",
                "parameters": {"measure": "degree"},
            },
        ],
        "output": {"directory": str(tmp_path), "summary": "summary.json"},
    }


@pytest.mark.parametrize("strict", [False, True])
def test_workflow_failures_are_persistent_and_reruns_are_fresh(tmp_path, strict):
    config = WorkflowConfig(workflow_config(tmp_path))
    runner = WorkflowRunner(config, strict=strict)
    if strict:
        with pytest.raises(AlgorithmError, match="Centrality measure 'missing'"):
            runner.run()
    else:
        assert not runner.run()["successful"]
    report = json.loads((tmp_path / "workflow_status.json").read_text())
    assert not report["successful"]
    assert [item["status"] for item in report["operations"]] == [
        "failed",
        "not_run" if strict else "success",
    ]
    config.operations[0]["parameters"]["measure"] = "degree"
    assert runner.run()["successful"]
    assert len(runner.results) == 2
    assert len(runner.operation_statuses) == 2


@pytest.mark.parametrize("continue_on_error", [False, True])
def test_cli_batch_failures_exit_nonzero(tmp_path, continue_on_error):
    path = tmp_path / "config.json"
    path.write_text(json.dumps(workflow_config(tmp_path)))
    args = ["run-config", str(path)]
    if continue_on_error:
        args.append("--continue-on-error")
    assert cli.main(args) == 1
    report = json.loads((tmp_path / "workflow_status.json").read_text())
    assert report["operations"][1]["status"] == (
        "success" if continue_on_error else "not_run"
    )


def test_status_write_failure_preserves_original_workflow_error(tmp_path):
    data = workflow_config(tmp_path)
    blocked = tmp_path / "blocked"
    blocked.write_text("not a directory")
    data["output"]["directory"] = str(blocked)
    runner = WorkflowRunner(WorkflowConfig(data), strict=True)
    with pytest.raises(AlgorithmError, match="Centrality measure 'missing'"):
        runner.run()
    assert not runner.successful


def test_status_report_does_not_overwrite_result_summary(tmp_path):
    data = workflow_config(tmp_path)
    data["operations"][0]["parameters"]["measure"] = "degree"
    data["output"]["summary"] = "workflow_status.json"
    runner = WorkflowRunner(WorkflowConfig(data))
    assert runner.run()["successful"]
    summary = json.loads((tmp_path / "workflow_status.json").read_text())
    assert len(summary) == 2
    report = json.loads((tmp_path / "workflow_status.report.json").read_text())
    assert report["successful"]


def test_status_only_write_failure_marks_run_unsuccessful(tmp_path, monkeypatch):
    import builtins

    data = workflow_config(tmp_path)
    data["operations"][0]["parameters"]["measure"] = "degree"
    runner = WorkflowRunner(WorkflowConfig(data))
    original_open = builtins.open

    def open_except_status(path, *args, **kwargs):
        if str(path).endswith("workflow_status.json"):
            raise PermissionError("status destination denied")
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", open_except_status)
    with pytest.raises(Py3plexIOError, match="status destination denied"):
        runner.run()
    assert not runner.successful
    runner.execute_operations()
    assert runner.successful


def test_capabilities_identifies_imported_package_and_interpreter(capsys):
    assert cli.main(["capabilities", "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["core"]["package_path"] == py3plex.__file__
    assert report["core"]["python_executable"] == sys.executable
