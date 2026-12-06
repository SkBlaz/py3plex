"""First-class node/edge embedding API."""

from .base import BaseEmbedding, EmbeddingResult
from .deepwalk import DeepWalkEmbedding
from .evaluation import evaluate_link_prediction_model
from .line import LINEEmbedding
from .link_prediction import LinkPredictionSplit, split_link_prediction
from .metapath2vec import MetaPath2VecEmbedding
from .multiplex import (
    BaseMultiLayerEmbedding,
    LayerRegularizedEmbedding,
    MELLEmbedding,
    MNEEmbedding,
    MultiLayerEmbeddingConfig,
    MultiLayerGNNEmbedding,
    MultiplexNode2Vec,
    NodeLayerIndexer,
    SupraAdjacencyEmbedding,
    SupraNetMFEmbedding,
    SupraNode2VecEmbedding,
    SupraSpectralEmbedding,
)
from .netmf import NetMFEmbedding
from .node2vec import Node2VecEmbedding

__all__ = [
    "BaseEmbedding",
    "EmbeddingResult",
    "Node2VecEmbedding",
    "DeepWalkEmbedding",
    "NetMFEmbedding",
    "LINEEmbedding",
    "MetaPath2VecEmbedding",
    "evaluate_link_prediction_model",
    "LinkPredictionSplit",
    "split_link_prediction",
    "NodeLayerIndexer",
    "MultiLayerEmbeddingConfig",
    "BaseMultiLayerEmbedding",
    "SupraNode2VecEmbedding",
    "SupraSpectralEmbedding",
    "SupraNetMFEmbedding",
    "MNEEmbedding",
    "MELLEmbedding",
    "MultiLayerGNNEmbedding",
    "MultiplexNode2Vec",
    "SupraAdjacencyEmbedding",
    "LayerRegularizedEmbedding",
]
