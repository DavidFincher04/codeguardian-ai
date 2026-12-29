"""W6 tiny training-step and model-encoding smoke tests on synthetic graphs."""

from __future__ import annotations

import copy
from typing import Any

import pytest
import torch

from app.analysis.ml.model import (
    CagGnn,
    DEFAULT_CONFIG,
    EDGE_TYPES,
    NODE_KINDS,
    SPECIAL_TOKENS,
    build_vocab,
    collate_encoded,
    encode_graph,
    forward_encoded,
)


def _synthetic_graph(index: int, *, edge_types: list[str] | None = None) -> dict[str, Any]:
    kinds = [NODE_KINDS[index % len(NODE_KINDS)], NODE_KINDS[(index + 3) % len(NODE_KINDS)]]
    graph: dict[str, Any] = {
        "nodes": [
            {"id": f"n{index}-0", "kind": kinds[0], "tokens": ["int", "x", "<NUM>"]},
            {"id": f"n{index}-1", "kind": kinds[1], "tokens": ["call", "x"]},
        ],
        "edges": [],
    }
    for offset, edge_type in enumerate(edge_types or list(EDGE_TYPES)):
        if offset % 2 == index % 2:
            graph["edges"].append(
                {
                    "source": f"n{index}-0",
                    "target": f"n{index}-1",
                    "type": edge_type,
                }
            )
    return graph


def _small_config() -> dict[str, Any]:
    config = copy.deepcopy(DEFAULT_CONFIG)
    config.update(
        {
            "token_embedding_dim": 8,
            "node_kind_embedding_dim": 4,
            "hidden_dim": 16,
            "num_layers": 2,
            "dropout": 0.2,
            "classifier_hidden_dim": 8,
        }
    )
    return config


def test_build_vocab_uses_specials_and_top_tokens() -> None:
    graphs = [
        {"nodes": [{"tokens": ["alpha", "beta", "<NUM>", "alpha"]}]},
        {"nodes": [{"tokens": ["alpha", "gamma", "beta"]}]},
    ]
    vocab = build_vocab(graphs, max_token_vocab=2, max_tokens=10)
    token_to_id = vocab["token_to_id"]
    assert vocab["specials"] == list(SPECIAL_TOKENS)
    for special_id, special in enumerate(SPECIAL_TOKENS):
        assert token_to_id[special] == special_id
    # alpha=2, beta=2, gamma=1 -> deterministic tie-break by token string
    assert token_to_id["alpha"] == 4
    assert token_to_id["beta"] == 5
    assert "gamma" not in token_to_id


def test_forward_and_training_step_on_synthetic_graphs() -> None:
    torch.manual_seed(7)
    graphs = [_synthetic_graph(i) for i in range(8)]
    vocab = build_vocab(graphs, max_token_vocab=100)
    config = _small_config()
    model = CagGnn(config, len(vocab["token_to_id"]))
    encoded = [
        encode_graph(
            graph,
            vocab["token_to_id"],
            max_tokens=10,
            node_kinds=NODE_KINDS,
            edge_types=EDGE_TYPES,
        )
        for graph in graphs
    ]
    batch = collate_encoded(encoded)
    assert batch["num_graphs"] == 8
    assert batch["node_kind_ids"].shape[0] == 16

    labels = torch.tensor([0.0, 1.0, 0.0, 1.0, 0.0, 1.0, 0.0, 1.0])
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.01)
    criterion = torch.nn.BCEWithLogitsLoss()

    model.train()
    logits, attention = model(
        node_kind_ids=batch["node_kind_ids"],
        token_ids=batch["token_ids"],
        token_mask=batch["token_mask"],
        edge_index=batch["edge_index"],
        edge_type=batch["edge_type"],
        batch_index=batch["batch_index"],
        num_graphs=batch["num_graphs"],
    )
    assert logits.shape == (8,)
    assert torch.isfinite(logits).all()
    assert attention.shape == (16,)
    assert torch.isfinite(attention).all()

    loss = criterion(logits, labels)
    optimizer.zero_grad(set_to_none=True)
    loss.backward()
    optimizer.step()
    assert torch.isfinite(loss)

    model.eval()
    logits_eval, attention_eval, _ = forward_encoded(model, encoded[:2])
    assert logits_eval.shape == (2,)
    assert attention_eval.shape == (4,)
    assert torch.isfinite(logits_eval).all()


def test_eval_forward_is_deterministic_and_state_dict_weights_only_roundtrip(
    tmp_path: Any,
) -> None:
    torch.manual_seed(11)
    graphs = [_synthetic_graph(i) for i in range(4)]
    vocab = build_vocab(graphs, max_token_vocab=100)
    config = _small_config()
    model = CagGnn(config, len(vocab["token_to_id"]))
    model.eval()
    encoded = [
        encode_graph(graph, vocab["token_to_id"], node_kinds=NODE_KINDS, edge_types=EDGE_TYPES)
        for graph in graphs
    ]
    with torch.inference_mode():
        first_logits, first_attention, _ = forward_encoded(model, encoded)
        second_logits, second_attention, _ = forward_encoded(model, encoded)
    assert torch.equal(first_logits, second_logits)
    assert torch.equal(first_attention, second_attention)

    path = tmp_path / "model.pt"
    state = {key: value.detach().clone() for key, value in model.state_dict().items()}
    torch.save(state, path)
    loaded = torch.load(path, map_location="cpu", weights_only=True)
    restored = CagGnn(config, len(vocab["token_to_id"]))
    restored.load_state_dict(loaded, strict=True)
    restored.eval()
    with torch.inference_mode():
        restored_logits, _, _ = forward_encoded(restored, encoded)
    assert torch.allclose(first_logits, restored_logits)


def test_attention_per_graph_sums_to_one_in_batch() -> None:
    torch.manual_seed(3)
    graphs = [
        _synthetic_graph(0, edge_types=["ast"]),
        _synthetic_graph(1, edge_types=[]),
        _synthetic_graph(2, edge_types=["cfg", "data"]),
    ]
    vocab = build_vocab(graphs, max_token_vocab=100)
    model = CagGnn(_small_config(), len(vocab["token_to_id"]))
    model.eval()
    encoded = [
        encode_graph(graph, vocab["token_to_id"], node_kinds=NODE_KINDS, edge_types=EDGE_TYPES)
        for graph in graphs
    ]
    with torch.inference_mode():
        _, attention, batch = forward_encoded(model, encoded)
    assert attention.shape == (sum(len(graph["nodes"]) for graph in graphs),)
    for graph_index in range(batch["num_graphs"]):
        mask = batch["batch_index"] == graph_index
        assert float(attention[mask].sum()) == pytest.approx(1.0, abs=1e-5)
