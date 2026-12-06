"""Structural argument contracts matching the CLI subparsers."""

from typing import Dict, Hashable, List, Optional, Protocol, TypedDict


class InputArgs(Protocol):
    input: str


class OptionalOutputArgs(InputArgs, Protocol):
    output: Optional[str]


class CreateArgs(Protocol):
    nodes: int
    layers: int
    type: str
    probability: float
    output: str
    seed: Optional[int]


class LoadArgs(OptionalOutputArgs, Protocol):
    info: bool
    stats: bool
    input_format: str


class CommunityArgs(OptionalOutputArgs, Protocol):
    algorithm: str
    resolution: float


class CentralityArgs(OptionalOutputArgs, Protocol):
    measure: str
    top: Optional[int]


class StatsArgs(OptionalOutputArgs, Protocol):
    measure: str
    layer: Optional[str]


class VisualizeArgs(InputArgs, Protocol):
    output: str
    layout: str
    width: int
    height: int


class ConvertArgs(InputArgs, Protocol):
    output: str


class AggregateArgs(ConvertArgs, Protocol):
    method: str


class QueryArgs(OptionalOutputArgs, Protocol):
    query: Optional[str]
    query_file: Optional[str]
    format: str
    input_format: str
    dsl: bool


class LintArgs(Protocol):
    query: Optional[str]
    query_file: Optional[str]
    network: Optional[str]
    explain: bool
    format: str


class SelftestArgs(Protocol):
    verbose: bool


class QuickstartArgs(Protocol):
    output_dir: Optional[str]
    keep_files: bool


class TutorialArgs(QuickstartArgs, Protocol):
    step: Optional[int]
    non_interactive: bool


class CapabilitiesArgs(Protocol):
    output_json: bool
    output_pretty: bool
    output_flat: bool
    output_fingerprint: bool


class CheckArgs(InputArgs, Protocol):
    strict: bool
    format: str


class RunConfigArgs(Protocol):
    config: str
    validate_only: bool
    continue_on_error: bool


class DynamicsArgs(OptionalOutputArgs, Protocol):
    model: str
    beta: float
    gamma: Optional[float]
    mu: Optional[float]
    sigma: Optional[float]
    steps: int
    replicates: int
    seed_fraction: float
    seed_nodes: Optional[List[str]]
    layers: Optional[List[str]]
    seed: Optional[int]
    format: str
    plot: bool
    plot_file: Optional[str]
    verbose: bool


class EmbedArgs(OptionalOutputArgs, Protocol):
    algorithm: str
    dimensions: int
    walk_length: int
    num_walks: int
    window_size: int
    p: float
    q: float
    metapath: Optional[str]
    workers: int
    seed: Optional[int]
    format: str
    verbose: bool


class EmbeddingParameters(TypedDict, total=False):
    method: str
    dimensions: int
    walk_length: int
    num_walks: int
    context_size: int
    window_size: int
    workers: int
    p: float
    q: float
    metapath: Optional[str]
    seed: Optional[int]


class EmbeddingNetworkStats(TypedDict):
    nodes: int
    edges: int
    layers: List[Hashable]


class EmbeddingOutput(TypedDict):
    algorithm: str
    parameters: EmbeddingParameters
    network: EmbeddingNetworkStats
    embeddings: Dict[str, List[float]]
