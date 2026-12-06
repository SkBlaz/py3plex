import shutil

import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
import numpy as np
from PIL import Image
import pytest

import create_flagship_image as flagship


def test_flagship_results_come_from_the_bundled_network():
    analysis = flagship.analyze_flagship(replicates=2)
    graph = analysis.network.core_network
    assert set(analysis.partition) == set(graph)
    assert set(analysis.positions) == {node[0] for node in graph}
    assert len(set(analysis.partition.values())) > 1
    assert np.isfinite(analysis.modularity)
    assert {item[1] for item in analysis.hubs.items} == set(analysis.network.layers)
    for node in analysis.hubs.items:
        assert analysis.hubs.attributes["degree"][node] == graph.degree(node)
        assert graph.degree(node) == max(
            graph.degree(candidate) for candidate in graph if candidate[1] == node[1]
        )
    trajectories = analysis.simulation.data["prevalence"]
    assert trajectories.shape == (2, 60)
    assert np.isfinite(trajectories).all()
    assert ((trajectories >= 0) & (trajectories <= 1)).all()
    control = analysis.uncoupled_network.core_network
    assert list(control) == list(graph)
    assert all(source[1] == target[1] for source, target in control.edges())
    assert set(control.edges(keys=True)) == {
        (source, target, key)
        for source, target, key in graph.edges(keys=True)
        if source[1] == target[1]
    }
    control_trajectories = analysis.uncoupled_simulation.data["prevalence"]
    np.testing.assert_array_equal(trajectories[:, 0], control_trajectories[:, 0])
    assert not np.array_equal(trajectories, control_trajectories)
    coupled_layers = analysis.simulation.data["prevalence_by_layer"]
    control_layers = analysis.uncoupled_simulation.data["prevalence_by_layer"]
    for coupled, uncoupled in zip(coupled_layers, control_layers):
        assert coupled[0] == uncoupled[0]
        assert set(coupled[0]) == {graph_node[1] for graph_node in graph}
    repeated = flagship.analyze_flagship(replicates=2)
    np.testing.assert_array_equal(trajectories, repeated.simulation.data["prevalence"])
    assert analysis.partition == repeated.partition


def test_flagship_uses_native_multilayer_renderer(monkeypatch):
    analysis = flagship.analyze_flagship(replicates=2)
    called = []
    native = flagship.draw_multilayer_default

    def record(*args, **kwargs):
        called.append(args[0])
        return native(*args, **kwargs)

    monkeypatch.setattr(flagship, "draw_multilayer_default", record)
    with plt.rc_context(flagship.TEX_STYLE):
        figure = flagship.create_flagship_figure(analysis)
    try:
        assert len(called) == 1
        assert sum(len(layer) for layer in called[0]) == len(
            analysis.network.core_network
        )
        assert all(text.get_usetex() for text in figure.texts)
        geometry = figure.axes[0]
        edges = [
            artist
            for artist in geometry.collections
            if isinstance(artist, LineCollection)
        ]
        assert sum(len(artist.get_segments()) for artist in edges) == sum(
            source[1] == target[1]
            for source, target in analysis.network.core_network.edges()
        )
        for artist in edges:
            np.testing.assert_array_equal(
                artist.get_offset_transform().transform(artist.get_offsets()),
                [[0, 0]],
            )
        assert geometry.lines
        assert any(
            not np.allclose(
                line.get_ydata(),
                np.interp(
                    line.get_xdata(),
                    [line.get_xdata()[0], line.get_xdata()[-1]],
                    [line.get_ydata()[0], line.get_ydata()[-1]],
                ),
            )
            for line in geometry.lines
        )
        assert all(
            np.max(line.get_ydata()) * 0.45 < geometry.get_ylim()[1]
            for line in geometry.lines
        )
    finally:
        plt.close(figure)


@pytest.mark.skipif(
    not all(shutil.which(tool) for tool in ("pdflatex", "pdftoppm")),
    reason="Actual LaTeX rendering requires pdflatex and pdftoppm",
)
def test_flagship_retains_layer_colors_without_leaking_figures(tmp_path):
    caller = plt.figure()
    before = set(plt.get_fignums())
    try:
        output = tmp_path / "new_directory" / "plate.png"
        assert flagship.render_flagship(output) == output
        assert set(plt.get_fignums()) == before
        with Image.open(output) as image:
            assert image.format == "PNG"
            assert image.mode == "RGB"
            assert image.width / image.height == 14 / 9
            red, green, blue = image.split()
            assert red.tobytes() != green.tobytes()
            assert green.tobytes() != blue.tobytes()
        with Image.open(output) as image:
            image.verify()
    finally:
        plt.close(caller)
