"""Render a scientific plate of real py3plex multiplex analyses.

Requires pdflatex and pdftoppm for genuine Computer Modern typography.
Run ``python create_flagship_image.py`` from the repository root.
"""

import argparse
from dataclasses import dataclass
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from typing import Any, Dict, Tuple

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection, PathCollection
from matplotlib.patches import FancyArrowPatch, Rectangle
from matplotlib.transforms import Affine2D, IdentityTransform
import networkx as nx
import numpy as np
from PIL import Image

from py3plex import config
from py3plex.algorithms.community_detection import multilayer_louvain
from py3plex.core.multinet import multi_layer_network
from py3plex.datasets import load_aarhus_cs
from py3plex.dsl import Q
from py3plex.dsl.warnings import suppress_warnings
from py3plex.exceptions import Py3plexIOError
from py3plex.visualization.multilayer import (
    draw_multiedges,
    draw_multilayer_default,
)

DEFAULT_OUTPUT = Path(__file__).resolve().parent / "example_images/py3plex_showcase.png"
LAYER_ORDER = ("coauthor", "facebook", "leisure", "lunch", "work")
LAYER_COLORS = {
    "coauthor": "#A33B40",
    "facebook": "#336E9B",
    "leisure": "#54834C",
    "lunch": "#B18422",
    "work": "#79609A",
}
TEX_STYLE = {
    "font.family": "serif",
    "font.serif": ["Computer Modern Roman"],
    "font.size": 12,
    "text.usetex": True,
    "pgf.texsystem": "pdflatex",
    "pgf.rcfonts": False,
    "axes.linewidth": 0.6,
    "axes.grid": False,
    "axes.edgecolor": "0.2",
    "xtick.labelsize": 11,
    "ytick.labelsize": 11,
    "savefig.facecolor": "white",
}


@dataclass
class FlagshipAnalysis:
    """Data shared by every panel; no illustrative or fabricated results."""

    network: multi_layer_network
    hubs: Any
    partition: Dict[Tuple[str, str], int]
    modularity: float
    simulation: Any
    uncoupled_network: multi_layer_network
    uncoupled_simulation: Any
    positions: Dict[str, Any]
    seed: int


def analyze_flagship(seed: int = 42, replicates: int = 24) -> FlagshipAnalysis:
    """Load Aarhus and execute a hub query, Louvain, and SIR simulation."""
    network = load_aarhus_cs()
    # This query ranks total replica degree, including loader-added coupling.
    with suppress_warnings("degree_ambiguity", "node_replica_confusion"):
        hubs = (
            Q.nodes()
            .compute("degree")
            .per_layer()
            .top_k(1, "degree")
            .end_grouping()
            .execute(network, progress=False)
        )
    partition, modularity = multilayer_louvain(
        network, gamma=1.0, omega=0.8, random_state=seed
    )
    uncoupled = network.to_multilayer(remove_coupling=True)

    def simulate(target: multi_layer_network) -> Any:
        return (
            Q.dynamics("SIR", beta=0.08, gamma=0.12)
            .seed(0.05)
            .random_seed(seed)
            .run(
                steps=60,
                replicates=replicates,
                track=["prevalence", "prevalence_by_layer"],
            )
            .execute(target)
        )

    simulation = simulate(network)
    uncoupled_simulation = simulate(uncoupled)
    physical = nx.Graph()
    physical.add_nodes_from(sorted({node[0] for node in network.core_network}))
    for source, target in network.core_network.edges():
        if source[1] == target[1]:
            physical.add_edge(source[0], target[0])
    positions = nx.spring_layout(physical, seed=seed, iterations=200)
    coordinates = np.array(list(positions.values()))
    lower = coordinates.min(axis=0)
    span = np.ptp(coordinates, axis=0)
    positions = {
        node: (position - lower) / span for node, position in positions.items()
    }
    return FlagshipAnalysis(
        network,
        hubs,
        partition,
        modularity,
        simulation,
        uncoupled,
        uncoupled_simulation,
        positions,
        seed,
    )


def _heading(fig: Any, x: float, y: float, letter: str, title: str) -> None:
    fig.text(x, y, rf"\textbf{{({letter})\quad {title}}}", fontsize=17)


def _draw_geometry(ax: Any, analysis: FlagshipAnalysis) -> None:
    network = analysis.network
    layers = []
    for layer in LAYER_ORDER:
        graph = network.core_network.subgraph(
            [node for node in network.core_network if node[1] == layer]
        ).copy()
        nx.set_node_attributes(
            graph, {node: 1.3 * analysis.positions[node[0]] for node in graph}, "pos"
        )
        layers.append(graph)
    draw_multilayer_default(
        layers,
        ax=ax,
        display=False,
        node_size=12,
        edge_size=0.45,
        background_color=None,
        networks_color="black",
        labels=False,
        node_labels=False,
        scale_by_size=False,
    )
    nodes = [artist for artist in ax.collections if isinstance(artist, PathCollection)]
    edges = [artist for artist in ax.collections if isinstance(artist, LineCollection)]
    for layer, artist in zip(LAYER_ORDER, nodes):
        artist.set_facecolor(LAYER_COLORS[layer])
        artist.set_edgecolor("white")
        artist.set_linewidth(0.2)
        artist.set_zorder(4)
    for layer, artist in zip(LAYER_ORDER, edges):
        artist.set_color(LAYER_COLORS[layer])
        artist.set_alpha(0.55)
        artist.set_zorder(3)
        # Native collections use a data-space offset for their implicit zero.
        artist.set_offset_transform(IdentityTransform())
    coupling = [
        (source, target)
        for source, target in network.core_network.edges()
        if abs(LAYER_ORDER.index(source[1]) - LAYER_ORDER.index(target[1])) == 1
    ]
    for lower, upper in zip(LAYER_ORDER, LAYER_ORDER[1:]):
        links = [
            (source, target)
            for source, target in coupling
            if {source[1], target[1]} == {lower, upper}
        ]
        draw_multiedges(
            layers,
            links,
            ax=ax,
            style="curve2_bezier",
            linecolor=LAYER_COLORS[lower],
            linepoints="-",
            alphachannel=0.16,
            linewidth=0.55,
            curve_height=1.18,
            linmod="upper",
            resolution=0.01,
        )
    # Flatten the library's diagonal projection, not its network topology.
    projection = Affine2D().scale(1, 0.45)
    for artist in [*ax.collections, *ax.lines]:
        if hasattr(artist, "get_offsets") and len(artist.get_offsets()) > 1:
            artist.set_offsets(projection.transform(artist.get_offsets()))
        else:
            artist.set_transform(projection + ax.transData)
    for line in ax.lines:
        line.set_zorder(1)
    for index, (layer, graph) in enumerate(zip(LAYER_ORDER, layers)):
        offset = index * config.MULTILAYER_LAYER_OFFSET
        ax.add_patch(
            Rectangle(
                (offset - 0.12, 0.45 * (offset - 0.12)),
                1.54,
                0.693,
                facecolor="none",
                edgecolor=LAYER_COLORS[layer],
                linewidth=0.6,
                linestyle=(0, (1, 3)),
                zorder=0,
            )
        )
        ax.text(
            offset + 0.65,
            0.45 * offset - 0.19,
            rf"\textit{{{layer}}}",
            ha="center",
            fontsize=13,
            color=LAYER_COLORS[layer],
        )
        ax.text(
            offset + 0.65,
            0.45 * offset - 0.36,
            rf"${graph.number_of_nodes()}\mathrm{{\,nodes}}$",
            ha="center",
            fontsize=10,
            color="0.35",
        )
    upper = max(
        [3.9] + [float(np.max(line.get_ydata())) * 0.45 + 0.15 for line in ax.lines]
    )
    ax.set(xlim=(-0.35, 7.65), ylim=(-0.55, upper))
    ax.axis("off")


def _draw_query(fig: Any, analysis: FlagshipAnalysis) -> None:
    _heading(fig, 0.045, 0.36, "b", "Query the network")
    code = [
        "(Q.nodes().compute('degree')",
        " .per_layer().top_k(1, 'degree')",
        " .end_grouping().execute(net))",
    ]
    for index, line in enumerate(code):
        fig.text(
            0.045,
            0.31 - index * 0.035,
            r"\texttt{" + line.replace("_", r"\_") + "}",
            fontsize=11,
        )
    fig.text(0.045, 0.15, "One top-ranked replica per layer.", fontsize=12)
    fig.text(
        0.045, 0.12, "Degree includes identity coupling.", fontsize=11, color="0.3"
    )
    fig.add_artist(
        FancyArrowPatch(
            (0.27, 0.265),
            (0.318, 0.265),
            transform=fig.transFigure,
            arrowstyle="-|>",
            mutation_scale=14,
            linewidth=0.9,
            color="0.2",
        )
    )
    ax = fig.add_axes((0.33, 0.12, 0.16, 0.205))
    ax.axis("off")
    ax.set(xlim=(0, 1), ylim=(0, 6.3))
    for x, label in ((0, "Layer"), (0.63, "ID"), (0.9, "$k$")):
        ax.text(x, 5.95, rf"\textbf{{{label}}}", fontsize=12)
    ax.plot([0, 1], [5.65, 5.65], color="0.2", linewidth=0.6)
    for index, (node, layer) in enumerate(analysis.hubs.items):
        degree = analysis.hubs.attributes["degree"][(node, layer)]
        y = 4.8 - index
        ax.text(0, y, layer, fontsize=12, color=LAYER_COLORS[layer])
        ax.text(0.63, y, node, fontsize=12)
        ax.text(0.9, y, str(int(degree)), fontsize=12)


def _draw_communities(ax: Any, analysis: FlagshipAnalysis) -> None:
    partition = analysis.partition
    communities = sorted(
        set(partition.values()),
        key=lambda c: -sum(label == c for label in partition.values()),
    )
    order = [
        node
        for community in communities
        for node in sorted(partition)
        if partition[node] == community
    ]
    adjacency = nx.to_numpy_array(analysis.network.core_network, nodelist=order)
    row, column = np.nonzero(adjacency)
    ax.scatter(column, row, s=1.4, color="black", linewidths=0)
    start = 0
    for community in communities:
        size = sum(label == community for label in partition.values())
        ax.add_patch(
            Rectangle(
                (start - 0.5, start - 0.5),
                size,
                size,
                facecolor="none",
                edgecolor="0.45",
                linewidth=0.5,
            )
        )
        start += size
    ax.set(
        xlim=(-1, len(order)),
        ylim=(len(order), -1),
        aspect="equal",
        xticks=[],
        yticks=[],
    )
    ax.set_xlabel("Node replicas, ordered by Louvain assignment", fontsize=11)


def _draw_dynamics(ax: Any, analysis: FlagshipAnalysis) -> None:
    trajectories = analysis.simulation.data["prevalence"]
    steps = np.arange(trajectories.shape[1])
    per_layer = analysis.simulation.data["prevalence_by_layer"]
    for layer in LAYER_ORDER:
        layer_trajectories = np.array(
            [[sample[layer] for sample in replicate] for replicate in per_layer]
        )
        ax.plot(
            steps,
            layer_trajectories.mean(axis=0),
            color=LAYER_COLORS[layer],
            linewidth=1.1,
            alpha=0.9,
        )
    ax.plot(
        steps,
        trajectories.mean(axis=0),
        color="black",
        linewidth=1.9,
        label="Full multiplex",
    )
    control = analysis.uncoupled_simulation.data["prevalence"]
    ax.plot(
        steps,
        control.mean(axis=0),
        color="black",
        linewidth=1.6,
        linestyle=(0, (4, 3)),
        label="Interlayer links removed",
    )
    ax.set(xlim=(0, 59), ylim=(0, 0.8))
    ax.set_xlabel("Simulation step", fontsize=12)
    ax.set_ylabel("Infected replica fraction", fontsize=11)
    ax.spines[["top", "right"]].set_visible(False)
    ax.set_yticks([0, 0.2, 0.4, 0.6, 0.8])
    ax.text(
        0.99,
        0.98,
        r"$\beta=0.08,\quad\gamma=0.12$",
        transform=ax.transAxes,
        ha="right",
        va="top",
        fontsize=12,
    )
    ax.text(
        0.99,
        0.84,
        rf"${len(trajectories)}$ matched replicates",
        transform=ax.transAxes,
        ha="right",
        va="top",
        fontsize=11,
    )
    ax.legend(
        loc="upper right",
        bbox_to_anchor=(1.01, 0.7),
        frameon=False,
        fontsize=10,
        handlelength=2.8,
    )


def create_flagship_figure(analysis: FlagshipAnalysis) -> Any:
    """Compose native visualization and analysis outputs as a scientific plate."""
    fig = plt.figure(figsize=(14, 9), facecolor="white")
    fig.text(0.045, 0.935, r"\textbf{py3plex}", fontsize=30)
    fig.text(0.23, 0.935, "Multilayer network analysis", fontsize=21)
    observed = sum(
        source[1] == target[1]
        for source, target in analysis.network.core_network.edges()
    )
    people = len({node[0] for node in analysis.network.core_network})
    fig.text(
        0.045,
        0.891,
        rf"Aarhus CS department \quad / \quad ${people}$ people"
        rf" \quad / \quad $5$ layers \quad / \quad ${observed}$ relationships",
        fontsize=13,
    )
    fig.add_artist(
        plt.Line2D(
            [0.045, 0.955],
            [0.865, 0.865],
            transform=fig.transFigure,
            color="0.2",
            linewidth=0.7,
        )
    )
    _heading(fig, 0.045, 0.82, "a", "Visualize the multilayer structure")
    geometry = fig.add_axes((0.03, 0.415, 0.47, 0.37))
    _draw_geometry(geometry, analysis)
    fig.text(
        0.045,
        0.405,
        r"\texttt{draw\_multilayer\_default} + \texttt{draw\_multiedges}",
        fontsize=11,
        color="0.3",
    )
    _draw_query(fig, analysis)
    _heading(fig, 0.555, 0.82, "c", "Multiplex Louvain communities")
    communities = fig.add_axes((0.59, 0.47, 0.32, 0.31))
    _draw_communities(communities, analysis)
    fig.text(
        0.555,
        0.405,
        rf"${len(set(analysis.partition.values()))}$ communities;"
        rf" $Q={analysis.modularity:.3f}$; $\gamma=1$, $\omega=0.8$.",
        fontsize=12,
    )
    _heading(fig, 0.555, 0.36, "d", "Measure interlayer spreading")
    fig.text(
        0.60,
        0.325,
        r"\texttt{Q.dynamics('SIR')}",
        fontsize=10,
        color="0.3",
    )
    dynamics = fig.add_axes((0.60, 0.17, 0.35, 0.14))
    _draw_dynamics(dynamics, analysis)
    fig.text(
        0.60,
        0.095,
        "Colors: layer means, as in (a). Same replicas and initial infections.",
        fontsize=10,
        color="0.3",
    )
    fig.add_artist(
        plt.Line2D(
            [0.045, 0.955],
            [0.075, 0.075],
            transform=fig.transFigure,
            color="0.2",
            linewidth=0.7,
        )
    )
    fig.text(
        0.045,
        0.04,
        r"\texttt{load\_aarhus\_cs()} \quad "
        r"Observed ties + identity coupling. Dynamics control removes coupling only.",
        fontsize=10,
        color="0.3",
    )
    fig.text(
        0.955,
        0.04,
        rf"Illustrative SIR experiment \quad / \quad seed ${analysis.seed}$",
        ha="right",
        fontsize=11,
        color="0.3",
    )
    return fig


def render_flagship(output: Path = DEFAULT_OUTPUT, seed: int = 42) -> Path:
    """Render with pdflatex; retain layer colors in the scientific plate."""
    output = Path(output)
    for executable in ("pdflatex", "pdftoppm"):
        if shutil.which(executable) is None:
            raise Py3plexIOError(f"Flagship rendering requires {executable} on PATH")
    analysis = analyze_flagship(seed)
    with plt.rc_context(TEX_STYLE):
        fig = create_flagship_figure(analysis)
        try:
            with TemporaryDirectory(prefix="py3plex-flagship-") as directory:
                pdf = Path(directory) / "plate.pdf"
                fig.savefig(pdf, backend="pgf")
                raster = Path(directory) / "plate"
                subprocess.run(
                    [
                        "pdftoppm",
                        "-r",
                        "140",
                        "-png",
                        "-singlefile",
                        str(pdf),
                        str(raster),
                    ],
                    check=True,
                    capture_output=True,
                )
                output.parent.mkdir(parents=True, exist_ok=True)
                with Image.open(raster.with_suffix(".png")) as image:
                    image.convert("RGB").save(output, optimize=True)
        finally:
            plt.close(fig)
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    print(render_flagship(args.output, args.seed))
