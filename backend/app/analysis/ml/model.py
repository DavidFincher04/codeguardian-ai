"""Pure-PyTorch CAG graph neural network shared by training and inference.

Contract: docs/workstreams.md §2.5 and docs/contracts/analyzers-and-ml.md.
The model consumes CagGraph JSON directly (no PyTorch Geometric, CPU friendly).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import torch
from torch import Tensor, nn

NODE_KINDS: tuple[str, ...] = (
    "entry",
    "exit",
    "declaration",
    "assignment",
    "call",
    "if",
    "loop",
    "switch",
    "return",
    "jump",
    "block-other",
    "expression-other",
)

EDGE_TYPES: tuple[str, ...] = ("ast", "cfg", "control", "data", "dom", "postdom")

SPECIAL_TOKENS: tuple[str, ...] = ("<PAD>", "<UNK>", "<STR>", "<NUM>")

PAD_ID = 0
UNK_ID = 1

DEFAULT_CONFIG: dict[str, Any] = {
    "schema_version": 1,
    "model_version": "cag-gnn-v1",
    "model_class": "CagGnn",
    "node_kinds": list(NODE_KINDS),
    "edge_types": list(EDGE_TYPES),
    "max_tokens": 10,
    "token_embedding_dim": 32,
    "node_kind_embedding_dim": 16,
    "hidden_dim": 64,
    "num_layers": 2,
    "dropout": 0.2,
    "classifier_hidden_dim": 64,
}


class GraphEncodingError(ValueError):
    """Raised when a graph cannot be encoded for the model."""


@dataclass
class EncodedGraph:
    node_ids: list[str]
    node_kind_ids: Tensor  # [N] long
    token_ids: Tensor  # [N, L] long
    token_mask: Tensor  # [N, L] float
    edge_index: Tensor  # [2, E] long (source, target)
    edge_type: Tensor  # [E] long
    node_count: int


def build_vocab(
    graphs: Sequence[Mapping[str, Any]],
    *,
    max_token_vocab: int = 5000,
    max_tokens: int = 10,
) -> dict[str, Any]:
    """Build the token vocabulary from the training split only."""
    counter: Counter[str] = Counter()
    specials = set(SPECIAL_TOKENS)
    for graph in graphs:
        for node in graph.get("nodes", []):
            tokens = node.get("tokens") or []
            if not isinstance(tokens, list):
                continue
            for token in tokens[:max_tokens]:
                token_str = str(token)
                if token_str in specials:
                    continue
                counter[token_str] += 1
    ranked = sorted(counter.items(), key=lambda item: (-item[1], item[0]))
    token_to_id: dict[str, int] = {
        token: index for index, token in enumerate(SPECIAL_TOKENS)
    }
    for token, _count in ranked[:max_token_vocab]:
        token_to_id[token] = len(token_to_id)
    return {
        "schema_version": 1,
        "specials": list(SPECIAL_TOKENS),
        "token_to_id": token_to_id,
    }


def _resolve_token_id(token: str, token_to_id: Mapping[str, int]) -> int:
    value = token_to_id.get(token)
    if value is None:
        value = token_to_id.get("<UNK>", UNK_ID)
    return int(value)


def encode_graph(
    graph: Mapping[str, Any],
    token_to_id: Mapping[str, int],
    *,
    max_tokens: int = 10,
    node_kinds: Sequence[str] = NODE_KINDS,
    edge_types: Sequence[str] = EDGE_TYPES,
) -> EncodedGraph:
    """Validate and tensorize a CagGraph mapping.

    Raises :class:`GraphEncodingError` for structurally invalid graphs. Valid
    CagGraph objects (including subsets of node kinds/edge types, zero edges
    and lite-mode graphs) always encode.
    """
    if not isinstance(graph, Mapping):
        raise GraphEncodingError("graph must be a mapping")
    raw_nodes = graph.get("nodes")
    raw_edges = graph.get("edges")
    if not isinstance(raw_nodes, list) or not raw_nodes:
        raise GraphEncodingError("graph must contain a non-empty nodes list")
    if not isinstance(raw_edges, list):
        raise GraphEncodingError("graph must contain an edges list")

    kind_to_id = {kind: index for index, kind in enumerate(node_kinds)}
    edge_to_id = {edge_type: index for index, edge_type in enumerate(edge_types)}
    pad_id = int(token_to_id.get("<PAD>", PAD_ID))
    unk_id = int(token_to_id.get("<UNK>", UNK_ID))

    node_ids: list[str] = []
    node_index: dict[str, int] = {}
    kind_ids: list[int] = []
    token_rows: list[list[int]] = []
    mask_rows: list[list[float]] = []

    for node in raw_nodes:
        if not isinstance(node, Mapping):
            raise GraphEncodingError("each node must be a mapping")
        node_id = node.get("id")
        if not isinstance(node_id, str) or not node_id:
            raise GraphEncodingError("each node must have a non-empty string id")
        if node_id in node_index:
            raise GraphEncodingError(f"duplicate node id: {node_id}")
        kind = node.get("kind")
        if kind not in kind_to_id:
            raise GraphEncodingError(f"unknown node kind: {kind!r}")
        tokens = node.get("tokens")
        if tokens is None:
            tokens = []
        if not isinstance(tokens, list):
            raise GraphEncodingError("node tokens must be a list")
        token_strings = [str(token) for token in tokens[:max_tokens]]
        if not token_strings:
            token_strings = ["<UNK>"]
        ids = [_resolve_token_id(token, token_to_id) for token in token_strings]
        mask = [1.0] * len(ids)
        while len(ids) < max_tokens:
            ids.append(pad_id)
            mask.append(0.0)
        node_index[node_id] = len(node_ids)
        node_ids.append(node_id)
        kind_ids.append(kind_to_id[kind])
        token_rows.append(ids)
        mask_rows.append(mask)

    sources: list[int] = []
    targets: list[int] = []
    types: list[int] = []
    for edge in raw_edges:
        if not isinstance(edge, Mapping):
            raise GraphEncodingError("each edge must be a mapping")
        source = edge.get("source")
        target = edge.get("target")
        edge_type = edge.get("type")
        if source not in node_index or target not in node_index:
            raise GraphEncodingError("edge references an unknown node id")
        if edge_type not in edge_to_id:
            raise GraphEncodingError(f"unknown edge type: {edge_type!r}")
        sources.append(node_index[source])
        targets.append(node_index[target])
        types.append(edge_to_id[edge_type])

    node_count = len(node_ids)
    if sources:
        edge_index = torch.tensor([sources, targets], dtype=torch.long)
        edge_type_tensor = torch.tensor(types, dtype=torch.long)
    else:
        edge_index = torch.zeros((2, 0), dtype=torch.long)
        edge_type_tensor = torch.zeros((0,), dtype=torch.long)

    return EncodedGraph(
        node_ids=node_ids,
        node_kind_ids=torch.tensor(kind_ids, dtype=torch.long),
        token_ids=torch.tensor(token_rows, dtype=torch.long),
        token_mask=torch.tensor(mask_rows, dtype=torch.float32),
        edge_index=edge_index,
        edge_type=edge_type_tensor,
        node_count=node_count,
    )


def collate_encoded(encoded: Sequence[EncodedGraph]) -> dict[str, Any]:
    """Build one disjoint-union batch from encoded graphs."""
    if not encoded:
        raise GraphEncodingError("cannot collate an empty graph list")
    kind_chunks: list[Tensor] = []
    token_chunks: list[Tensor] = []
    mask_chunks: list[Tensor] = []
    edge_sources: list[Tensor] = []
    edge_targets: list[Tensor] = []
    edge_types: list[Tensor] = []
    batch_chunks: list[Tensor] = []
    node_counts: list[int] = []
    offset = 0

    for graph_index, item in enumerate(encoded):
        count = item.node_count
        node_counts.append(count)
        kind_chunks.append(item.node_kind_ids)
        token_chunks.append(item.token_ids)
        mask_chunks.append(item.token_mask)
        batch_chunks.append(
            torch.full((count,), graph_index, dtype=torch.long)
        )
        if item.edge_index.shape[1] > 0:
            edge_sources.append(item.edge_index[0] + offset)
            edge_targets.append(item.edge_index[1] + offset)
            edge_types.append(item.edge_type)
        offset += count

    if edge_sources:
        edge_index = torch.stack(
            [torch.cat(edge_sources), torch.cat(edge_targets)], dim=0
        )
        edge_type = torch.cat(edge_types)
    else:
        edge_index = torch.zeros((2, 0), dtype=torch.long)
        edge_type = torch.zeros((0,), dtype=torch.long)

    return {
        "node_kind_ids": torch.cat(kind_chunks, dim=0),
        "token_ids": torch.cat(token_chunks, dim=0),
        "token_mask": torch.cat(mask_chunks, dim=0),
        "edge_index": edge_index,
        "edge_type": edge_type,
        "batch_index": torch.cat(batch_chunks, dim=0),
        "node_counts": node_counts,
        "num_graphs": len(encoded),
    }


def split_attention(
    attention: Tensor, encoded: Sequence[EncodedGraph]
) -> list[list[float]]:
    """Slice flat per-node attention back into per-graph weight lists."""
    values = attention.detach().to("cpu").tolist()
    result: list[list[float]] = []
    offset = 0
    for item in encoded:
        count = item.node_count
        result.append([float(v) for v in values[offset : offset + count]])
        offset += count
    return result


class RelationAwareGINLayer(nn.Module):
    """Relation-aware GIN layer: per-relation neighbour sums + self + MLP."""

    def __init__(self, hidden_dim: int, num_edge_types: int, dropout: float) -> None:
        super().__init__()
        self.self_linear = nn.Linear(hidden_dim, hidden_dim)
        self.relation_linears = nn.ModuleList(
            [
                nn.Linear(hidden_dim, hidden_dim, bias=False)
                for _ in range(num_edge_types)
            ]
        )
        self.mlp = nn.Sequential(
            nn.Linear(hidden_dim, hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, hidden_dim),
        )
        self.norm = nn.LayerNorm(hidden_dim)
        self.dropout = nn.Dropout(dropout)

    def forward(self, x: Tensor, edge_index: Tensor, edge_type: Tensor) -> Tensor:
        neighbor = torch.zeros_like(x)
        if edge_index.numel() > 0:
            sources = edge_index[0]
            targets = edge_index[1]
            for relation_id, linear in enumerate(self.relation_linears):
                mask = edge_type == relation_id
                if not bool(mask.any()):
                    continue
                aggregated = torch.zeros_like(x)
                aggregated.index_add_(0, targets[mask], x[sources[mask]])
                neighbor = neighbor + linear(aggregated)
        out = self.self_linear(x) + neighbor
        out = self.mlp(out)
        out = self.norm(out)
        out = self.dropout(out)
        return x + out


class CagGnn(nn.Module):
    """CAG GNN: token/kind embeddings, relation-aware GIN layers, attention pool."""

    def __init__(self, config: Mapping[str, Any], vocab_size: int) -> None:
        super().__init__()
        node_kinds = list(config.get("node_kinds", NODE_KINDS))
        edge_types = list(config.get("edge_types", EDGE_TYPES))
        if tuple(node_kinds) != NODE_KINDS:
            raise ValueError("config node_kinds must match the frozen order")
        if tuple(edge_types) != EDGE_TYPES:
            raise ValueError("config edge_types must match the frozen order")

        self.max_tokens = int(config.get("max_tokens", 10))
        token_dim = int(config.get("token_embedding_dim", 32))
        kind_dim = int(config.get("node_kind_embedding_dim", 16))
        hidden_dim = int(config.get("hidden_dim", 64))
        num_layers = int(config.get("num_layers", 2))
        dropout = float(config.get("dropout", 0.2))
        classifier_hidden = int(config.get("classifier_hidden_dim", 64))

        self.vocab_size = int(vocab_size)
        self.hidden_dim = hidden_dim
        self.token_embedding = nn.Embedding(self.vocab_size, token_dim, padding_idx=PAD_ID)
        self.kind_embedding = nn.Embedding(len(node_kinds), kind_dim)
        self.input_projection = nn.Sequential(
            nn.Linear(token_dim + kind_dim, hidden_dim),
            nn.ReLU(),
        )
        self.layers = nn.ModuleList(
            [
                RelationAwareGINLayer(hidden_dim, len(edge_types), dropout)
                for _ in range(num_layers)
            ]
        )
        self.attention_score = nn.Linear(hidden_dim, 1)
        self.classifier = nn.Sequential(
            nn.Linear(hidden_dim, classifier_hidden),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(classifier_hidden, 1),
        )

    def forward(
        self,
        node_kind_ids: Tensor,
        token_ids: Tensor,
        token_mask: Tensor,
        edge_index: Tensor,
        edge_type: Tensor,
        batch_index: Tensor,
        num_graphs: int,
    ) -> tuple[Tensor, Tensor]:
        token_emb = self.token_embedding(token_ids)  # [N, L, D]
        mask = token_mask.unsqueeze(-1)
        summed = (token_emb * mask).sum(dim=1)
        denom = mask.sum(dim=1).clamp(min=1.0)
        token_pooled = summed / denom  # [N, D]
        kind_emb = self.kind_embedding(node_kind_ids)  # [N, K]
        hidden = self.input_projection(torch.cat([token_pooled, kind_emb], dim=-1))

        for layer in self.layers:
            hidden = layer(hidden, edge_index, edge_type)

        scores = self.attention_score(hidden).squeeze(-1)  # [N]
        max_scores = torch.full(
            (num_graphs,), float("-inf"), dtype=scores.dtype, device=scores.device
        )
        max_scores.scatter_reduce_(
            0, batch_index, scores, reduce="amax", include_self=True
        )
        exp_scores = torch.exp(scores - max_scores[batch_index])
        denominators = torch.zeros(
            num_graphs, dtype=scores.dtype, device=scores.device
        ).index_add_(0, batch_index, exp_scores)
        attention = exp_scores / denominators[batch_index].clamp(min=1e-12)

        graph_embedding = torch.zeros(
            num_graphs, self.hidden_dim, dtype=hidden.dtype, device=hidden.device
        ).index_add_(0, batch_index, hidden * attention.unsqueeze(-1))
        logits = self.classifier(graph_embedding).squeeze(-1)
        return logits, attention


def forward_encoded(
    model: CagGnn, encoded: Sequence[EncodedGraph]
) -> tuple[Tensor, Tensor, dict[str, Any]]:
    batch = collate_encoded(encoded)
    logits, attention = model(
        node_kind_ids=batch["node_kind_ids"],
        token_ids=batch["token_ids"],
        token_mask=batch["token_mask"],
        edge_index=batch["edge_index"],
        edge_type=batch["edge_type"],
        batch_index=batch["batch_index"],
        num_graphs=batch["num_graphs"],
    )
    return logits, attention, batch


__all__ = [
    "CagGnn",
    "DEFAULT_CONFIG",
    "EDGE_TYPES",
    "EncodedGraph",
    "GraphEncodingError",
    "NODE_KINDS",
    "PAD_ID",
    "RelationAwareGINLayer",
    "SPECIAL_TOKENS",
    "UNK_ID",
    "build_vocab",
    "collate_encoded",
    "encode_graph",
    "forward_encoded",
    "split_attention",
]
