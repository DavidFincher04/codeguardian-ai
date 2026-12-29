"""W6 training, validation-only threshold selection, test evaluation and export.

Usage (from the repo root, after ``preprocess.py`` has produced the splits):

    python ml/training/train.py
    python ml/training/train.py --run-ablation   # optional AST-only retrain

The test split is evaluated once, after the best validation checkpoint and the
band thresholds have been frozen. All reported numbers are measured outputs.
"""

from __future__ import annotations

import argparse
import copy
import math
import platform
import random
import sys
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np
import torch

from common import (
    ARTIFACTS_DIR,
    LOGS_DIR,
    MANIFESTS_DIR,
    REPO_ROOT,
    SPLITS_DIR,
    ensure_backend_on_path,
    iter_jsonl,
    read_json,
    write_json,
)
from baselines import ast_only_graphs, majority_baseline
from evaluate import (
    average_precision_score,
    binary_metrics,
    evaluate_split,
    roc_auc_score,
    select_thresholds,
)

ensure_backend_on_path()

from app.analysis.ml.model import (  # noqa: E402
    CagGnn,
    DEFAULT_CONFIG,
    EDGE_TYPES,
    NODE_KINDS,
    EncodedGraph,
    build_vocab,
    collate_encoded,
    encode_graph,
    forward_encoded,
)
from app.schemas.results import ModelCard  # noqa: E402

DEFAULT_ARTIFACT_DIR = ARTIFACTS_DIR / "cag-gnn-v1"
MODEL_VERSION = "cag-gnn-v1"
PREPROCESSING_MANIFEST = MANIFESTS_DIR / "preprocessing.json"
DATASET_MANIFEST = MANIFESTS_DIR / "dataset.json"


def set_seeds(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.use_deterministic_algorithms(True)


def load_split(name: str) -> list[dict[str, Any]]:
    path = SPLITS_DIR / f"{name}.jsonl"
    if not path.is_file():
        raise SystemExit(
            f"missing processed split {path}; run ml/training/preprocess.py first"
        )
    records = list(iter_jsonl(path))
    if not records:
        raise SystemExit(f"processed split {path} is empty")
    return records


def encode_split(
    records: Sequence[Mapping[str, Any]],
    token_to_id: Mapping[str, int],
    *,
    max_tokens: int,
) -> list[EncodedGraph]:
    return [
        encode_graph(
            record["graph"],
            token_to_id,
            max_tokens=max_tokens,
            node_kinds=NODE_KINDS,
            edge_types=EDGE_TYPES,
        )
        for record in records
    ]


def predict_probabilities(
    model: CagGnn,
    encoded: Sequence[EncodedGraph],
    *,
    batch_size: int,
) -> list[float]:
    model.eval()
    probabilities: list[float] = []
    with torch.inference_mode():
        for start in range(0, len(encoded), batch_size):
            chunk = encoded[start : start + batch_size]
            logits, _attention, _batch = forward_encoded(model, chunk)
            probabilities.extend(
                float(value) for value in torch.sigmoid(logits).to("cpu").tolist()
            )
    return probabilities


def train_model(
    *,
    name: str,
    train_records: Sequence[Mapping[str, Any]],
    validation_records: Sequence[Mapping[str, Any]],
    test_records: Sequence[Mapping[str, Any]],
    token_to_id: Mapping[str, int],
    config: Mapping[str, Any],
    seed: int,
    max_epochs: int,
    batch_size: int,
    learning_rate: float,
    weight_decay: float,
    patience: int,
    eval_batch_size: int,
    verbose: bool = True,
    skip_test: bool = False,
) -> dict[str, Any]:
    """Train one model; returns predictions, history and metric data."""
    set_seeds(seed)
    max_tokens = int(config["max_tokens"])
    train_encoded = encode_split(train_records, token_to_id, max_tokens=max_tokens)
    validation_encoded = encode_split(
        validation_records, token_to_id, max_tokens=max_tokens
    )
    test_encoded = (
        []
        if skip_test
        else encode_split(test_records, token_to_id, max_tokens=max_tokens)
    )
    train_labels = [int(record["target"]) for record in train_records]
    validation_labels = [int(record["target"]) for record in validation_records]
    test_labels = [int(record["target"]) for record in test_records]

    model = CagGnn(config, len(token_to_id))
    optimizer = torch.optim.AdamW(
        model.parameters(), lr=learning_rate, weight_decay=weight_decay
    )
    criterion = torch.nn.BCEWithLogitsLoss()

    history: list[dict[str, Any]] = []
    best_state: dict[str, torch.Tensor] | None = None
    best_epoch = 0
    best_key: tuple[float, float] | None = None
    stale_epochs = 0
    epochs_run = 0

    for epoch in range(1, max_epochs + 1):
        epoch_start = time.perf_counter()
        model.train()
        order = list(range(len(train_encoded)))
        random.Random(seed * 100_000 + epoch).shuffle(order)
        total_loss = 0.0
        seen = 0
        for start in range(0, len(order), batch_size):
            batch_indices = order[start : start + batch_size]
            batch = [train_encoded[index] for index in batch_indices]
            labels = torch.tensor(
                [train_labels[index] for index in batch_indices], dtype=torch.float32
            )
            optimizer.zero_grad(set_to_none=True)
            logits, _attention, _collated = forward_encoded(model, batch)
            loss = criterion(logits, labels)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=5.0)
            optimizer.step()
            total_loss += float(loss.detach()) * len(batch_indices)
            seen += len(batch_indices)
        train_loss = total_loss / max(seen, 1)

        validation_probabilities = predict_probabilities(
            model, validation_encoded, batch_size=eval_batch_size
        )
        validation_array = np.asarray(validation_probabilities, dtype=np.float64)
        validation_label_array = np.asarray(validation_labels, dtype=np.float64)
        validation_loss = float(
            np.mean(
                np.logaddexp(0.0, validation_array)
                - validation_label_array * validation_array
            )
        )
        validation_metrics_05 = binary_metrics(
            validation_labels, validation_probabilities, 0.5
        )
        key = (validation_metrics_05.roc_auc, -validation_loss)
        improved = best_key is None or key > best_key
        if improved:
            best_key = key
            best_epoch = epoch
            best_state = {
                parameter_name: tensor.detach().clone()
                for parameter_name, tensor in model.state_dict().items()
            }
            stale_epochs = 0
        else:
            stale_epochs += 1
        epochs_run = epoch
        epoch_seconds = time.perf_counter() - epoch_start
        history.append(
            {
                "epoch": epoch,
                "train_loss": round(train_loss, 6),
                "validation_loss": round(validation_loss, 6),
                "validation_accuracy_at_0_5": validation_metrics_05.accuracy,
                "validation_f1_at_0_5": validation_metrics_05.f1,
                "validation_roc_auc": validation_metrics_05.roc_auc,
                "validation_pr_auc": validation_metrics_05.pr_auc,
                "epoch_seconds": round(epoch_seconds, 2),
                "improved": improved,
            }
        )
        if verbose:
            print(
                f"[{name}] epoch {epoch:02d} train_loss={train_loss:.4f} "
                f"val_loss={validation_loss:.4f} val_auc={validation_metrics_05.roc_auc:.4f} "
                f"val_f1@0.5={validation_metrics_05.f1:.4f} "
                f"{'*' if improved else ''} ({epoch_seconds:.1f}s)",
                flush=True,
            )
        if stale_epochs >= patience:
            if verbose:
                print(
                    f"[{name}] early stopping after epoch {epoch} "
                    f"(best epoch {best_epoch})",
                    flush=True,
                )
            break

    if best_state is None:
        raise RuntimeError("training did not produce a checkpoint")
    model.load_state_dict(best_state)
    model.eval()

    validation_probabilities = predict_probabilities(
        model, validation_encoded, batch_size=eval_batch_size
    )
    thresholds = select_thresholds(validation_labels, validation_probabilities)
    threshold = float(thresholds["high_min"])

    validation_block = evaluate_split(
        validation_labels, validation_probabilities, threshold
    )
    validation_probabilities_05 = binary_metrics(
        validation_labels, validation_probabilities, 0.5
    )

    base_training = {
        "seed": seed,
        "max_epochs": max_epochs,
        "epochs_run": epochs_run,
        "best_epoch": best_epoch,
        "batch_size": batch_size,
        "learning_rate": learning_rate,
        "weight_decay": weight_decay,
        "early_stopping_patience": patience,
        "optimizer": "AdamW",
        "loss": "BCEWithLogitsLoss",
        "gradient_clip_norm": 5.0,
        "parameters": int(sum(p.numel() for p in model.parameters())),
        "hardware": (
            f"CPU ({platform.machine()}, {torch.get_num_threads()} torch threads), "
            f"torch {torch.__version__}"
        ),
        "history": history,
    }
    if skip_test:
        return {
            "name": name,
            "model": model,
            "thresholds": thresholds,
            "validation": validation_block,
            "validation_at_0_5": {
                "metrics": validation_probabilities_05.as_model_card_metrics(),
                "support": dict(validation_probabilities_05.support),
            },
            "test": None,
            "baselines": {
                "majority_train": majority_baseline(train_labels, train_labels),
                "majority_validation": majority_baseline(
                    train_labels, validation_labels
                ),
            },
            "training": base_training,
            "error_analysis": None,
        }

    # Test split is evaluated exactly once, after thresholds are frozen.
    test_probabilities = predict_probabilities(
        model, test_encoded, batch_size=eval_batch_size
    )
    test_block = evaluate_split(test_labels, test_probabilities, threshold)

    train_baseline = majority_baseline(train_labels, train_labels)
    validation_baseline = majority_baseline(train_labels, validation_labels)
    test_baseline = majority_baseline(train_labels, test_labels)

    misclassified: list[dict[str, Any]] = []
    for record, probability, label in zip(test_records, test_probabilities, test_labels):
        predicted = 1 if probability >= threshold else 0
        if predicted == label:
            continue
        graph = record.get("graph", {})
        stats = graph.get("stats", {}) if isinstance(graph, Mapping) else {}
        misclassified.append(
            {
                "id": record.get("id"),
                "project": record.get("project"),
                "function_name": record.get("function_name"),
                "start_line": record.get("start_line"),
                "end_line": record.get("end_line"),
                "target": int(label),
                "predicted": int(predicted),
                "error_type": "false_positive" if predicted == 1 else "false_negative",
                "risk_probability": round(float(probability), 4),
                "node_count": int(
                    stats.get("node_count", len(graph.get("nodes", [])))
                ),
                "total_edges": int(
                    stats.get("total_edges", len(graph.get("edges", [])))
                ),
            }
        )
    false_positives = sorted(
        (item for item in misclassified if item["error_type"] == "false_positive"),
        key=lambda item: (-item["risk_probability"], str(item["id"])),
    )[:5]
    false_negatives = sorted(
        (item for item in misclassified if item["error_type"] == "false_negative"),
        key=lambda item: (item["risk_probability"], str(item["id"])),
    )[:5]

    return {
        "name": name,
        "model": model,
        "thresholds": thresholds,
        "validation": validation_block,
        "validation_at_0_5": {
            "metrics": validation_probabilities_05.as_model_card_metrics(),
            "support": dict(validation_probabilities_05.support),
        },
        "test": test_block,
        "baselines": {
            "majority_train": train_baseline,
            "majority_validation": validation_baseline,
            "majority_test": test_baseline,
        },
        "training": base_training,
        "error_analysis": {
            "test_misclassified_count": len(misclassified),
            "false_positives": false_positives,
            "false_negatives": false_negatives,
        },
    }


def build_config(vocab_size: int) -> dict[str, Any]:
    config = copy.deepcopy(DEFAULT_CONFIG)
    config["model_version"] = MODEL_VERSION
    config["vocab_size"] = int(vocab_size)
    return config


def export_artifact(
    *,
    artifact_dir: Path,
    result: dict[str, Any],
    vocab: dict[str, Any],
    config: dict[str, Any],
    preprocessing: Mapping[str, Any],
    dataset: Mapping[str, Any],
) -> dict[str, Any]:
    """Write the seven artifact files and return the merged metrics payload."""
    artifact_dir.mkdir(parents=True, exist_ok=True)
    model: CagGnn = result["model"]
    state_dict = {
        key: value.detach().to("cpu").clone() for key, value in model.state_dict().items()
    }
    torch.save(state_dict, artifact_dir / "model.pt")
    write_json(artifact_dir / "vocab.json", vocab)
    write_json(artifact_dir / "config.json", config)
    write_json(artifact_dir / "thresholds.json", result["thresholds"])

    counts_source = preprocessing.get("counts", {})
    dataset_counts = {
        "raw": int(counts_source["raw"]),
        "deduped": int(counts_source["deduped"]),
        "eligible": int(counts_source["eligible"]),
        "skipped": int(counts_source["skipped"]),
        "train": int(counts_source["train"]),
        "validation": int(counts_source["validation"]),
        "test": int(counts_source["test"]),
    }
    test_metrics = dict(result["test"]["metrics"])
    test_support = dict(result["test"]["support"])
    validation_metrics = dict(result["validation"]["metrics"])
    validation_support = dict(result["validation"]["support"])
    majority_test = result["baselines"]["majority_test"]

    metrics_payload: dict[str, Any] = {
        "schema_version": 1,
        "model_version": MODEL_VERSION,
        "dataset": {
            "name": dataset.get("name"),
            "download_url": dataset.get("download_url"),
            "source_page": dataset.get("source_page"),
            "sha256": dataset.get("sha256"),
            "access_date": dataset.get("access_date"),
            "license": dataset.get("license"),
            "counts": dataset_counts,
            "split_seed": preprocessing.get("seed"),
            "graph_builder": preprocessing.get("graph_builder"),
            "leakage_checks": preprocessing.get("leakage_checks"),
        },
        "thresholds": {
            **result["thresholds"],
            "selection_split": "validation",
            "high_min_objective": "maximize positive-class F1 on validation grid 0.01..0.99",
            "low_max_objective": (
                "maximize negative-class F1 on validation grid below high_min"
            ),
            "band_rule": "p < low_max -> low; low_max <= p < high_min -> medium; p >= high_min -> high",
        },
        "validation": {
            "threshold": result["validation"]["threshold"],
            "metrics": validation_metrics,
            "support": validation_support,
            "at_0_5": result["validation_at_0_5"],
            "baseline_majority": result["baselines"]["majority_validation"],
        },
        "test": {
            "threshold": result["test"]["threshold"],
            "metrics": test_metrics,
            "support": test_support,
            "baseline_majority": majority_test,
            "ablation_ast_only": result.get("ablation_ast_only"),
            "evaluated_once_after_threshold_selection": True,
        },
        "training": {
            key: value
            for key, value in result["training"].items()
            if key != "history"
        },
        "error_analysis": result["error_analysis"],
        "split_counts": {
            "train": int(counts_source["train"]),
            "validation": int(counts_source["validation"]),
            "test": int(counts_source["test"]),
        },
    }
    write_json(artifact_dir / "metrics.json", metrics_payload)

    model_card = {
        "schema_version": "model-card-1",
        "model_version": MODEL_VERSION,
        "title": "CodeGuardian AI CAG-GNN v1 — function-level security-defect risk scorer",
        "summary": (
            "Pure-PyTorch relation-aware graph neural network over statement-level "
            "control-attention graphs (CAG) built from C/C++ functions. It outputs a "
            "calibrated-style risk probability and node attention weights for "
            "security-defect risk; it is a research prototype trained on the Devign "
            "(CodeXGLUE) dataset and is not a per-CWE detector or proof of exploitability."
        ),
        "intended_use": (
            "Research and demonstration of function-level security-defect risk scoring "
            "on C/C++ CAG graphs inside CodeGuardian AI, to help prioritise manual review "
            "alongside static-analysis findings."
        ),
        "out_of_scope_use": (
            "Not for vulnerability detection claims, CWE classification, exploitability "
            "proof, automated blocking, compliance or any production security decision."
        ),
        "dataset": {
            "name": "Devign / CodeXGLUE defect-detection dataset (C/C++ functions from FFmpeg and QEMU)",
            "source": (
                "https://github.com/microsoft/CodeXGLUE/tree/main/Code-Code/Defect-detection "
                "(Google Drive download; mirror https://huggingface.co/datasets/google/code_x_glue_cc_defect_detection; "
                f"accessed {dataset.get('access_date')})"
            ),
            "license": (
                "MIT (Microsoft CodeXGLUE repository); Hugging Face mirror metadata lists "
                "'c-uda'. Raw data is not redistributed in this repository."
            ),
            "label_definition": (
                "Binary function-level label from Devign: 1 = function has a security defect "
                "(target=1), 0 = no security defect. Labels are not mapped to specific CWEs."
            ),
            "caveat": (
                "Synthetic crowd/commit-derived labels from FFmpeg and QEMU, imbalanced and "
                "dominated by a few large commit groups; only functions that parse and build "
                "a CAG in full mode are eligible. Metrics are measured on a held-out grouped "
                "test split and must not be read as real-world vulnerability detection accuracy."
            ),
            "counts": dataset_counts,
        },
        "graph": {
            "mode": str(preprocessing.get("graph_builder", {}).get("mode", "full")),
            "builder_version": str(
                preprocessing.get("graph_builder", {}).get("builder_version", "1.0.0")
            ),
            "node_kinds": list(NODE_KINDS),
            "edge_types": list(EDGE_TYPES),
            "caveat": (
                "Statement-level CAG-inspired graph with 12 node kinds and 6 directed edge "
                "families (ast, cfg, control, data, dom, postdom). It approximates the "
                "Devign/CAG program semantics with a supported C subset; unsupported "
                "constructs are skipped and pointer/field/array data flow is conservatively omitted."
            ),
        },
        "training": {
            "seed": int(result["training"]["seed"]),
            "epochs": int(result["training"]["epochs_run"]),
            "batch_size": int(result["training"]["batch_size"]),
            "learning_rate": float(result["training"]["learning_rate"]),
            "parameters": int(result["training"]["parameters"]),
            "hardware": str(result["training"]["hardware"]),
            "selected_threshold": float(result["thresholds"]["high_min"]),
        },
        "evaluation": {
            "split": "test",
            "metrics": test_metrics,
            "baseline_majority": {
                "accuracy": float(majority_test["accuracy"]),
                "f1": float(majority_test["f1"]),
            },
            "ablation_ast_only": result.get("ablation_ast_only"),
        },
        "limitations": [
            "Trained on the public Devign (CodeXGLUE) dataset (FFmpeg and QEMU C/C++ functions); labels are function-level security-defect labels without CWE granularity and may contain noise.",
            "Only C/C++ functions that parse and build a CAG graph in full mode are eligible; parse failures, unsupported constructs and oversized functions are skipped (see preprocessing manifest).",
            "Splits are grouped by (project, commit_id) with a fixed seed and capped at 6,000 functions; measured performance describes this dataset slice, not arbitrary real-world C/C++ code.",
            "CAG risk scores are statistical signals for prioritisation alongside static analysis; they are not proof that a vulnerability exists or is exploitable, and must not be used as the sole basis for security decisions.",
            "The model uses a compact pure-PyTorch implementation (token/kind embeddings, two relation-aware GIN layers, attention pooling) with no pretrained code model or LLM; Graph mode is 'full' but omits pointer/field/array data flow.",
            "Threshold bands were selected on the validation split only; the test split was evaluated once and no test-set tuning was performed.",
        ],
        "citation": {
            "paper": (
                "Devign: Effective Vulnerability Identification by Learning Comprehensive "
                "Program Semantics via Graph Neural Networks"
            ),
            "doi": "10.48550/arXiv.1909.03496",
        },
    }
    validated_card = ModelCard.model_validate(model_card)
    write_json(artifact_dir / "model-card.json", validated_card.model_dump(mode="json"))

    import hashlib

    hashes: dict[str, str] = {}
    for name in ("model.pt", "vocab.json", "config.json", "thresholds.json"):
        digest = hashlib.sha256((artifact_dir / name).read_bytes()).hexdigest()
        hashes[name] = digest
    manifest = {"artifact_version": MODEL_VERSION, "files": hashes}
    write_json(artifact_dir / "manifest.json", manifest)
    return metrics_payload


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--epochs", type=int, default=20)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--eval-batch-size", type=int, default=64)
    parser.add_argument("--learning-rate", type=float, default=0.0005)
    parser.add_argument("--weight-decay", type=float, default=0.05)
    parser.add_argument("--patience", type=int, default=6)
    parser.add_argument("--max-token-vocab", type=int, default=5000)
    parser.add_argument("--artifact-dir", type=Path, default=DEFAULT_ARTIFACT_DIR)
    parser.add_argument(
        "--run-ablation",
        action="store_true",
        help="also train and evaluate the optional AST-only ablation",
    )
    parser.add_argument(
        "--threads",
        type=int,
        default=1,
        help="torch CPU threads; 1 keeps reductions bit-reproducible on CPU",
    )
    parser.add_argument(
        "--selection-only",
        action="store_true",
        help=(
            "validation-only hyperparameter probe: never scores the test split and "
            "writes no artifact"
        ),
    )
    args = parser.parse_args(argv)
    torch.set_num_threads(max(1, int(args.threads)))

    started = time.perf_counter()
    preprocessing = read_json(PREPROCESSING_MANIFEST)
    dataset = read_json(DATASET_MANIFEST)
    train_records = load_split("train")
    validation_records = load_split("validation")
    test_records = load_split("test")

    print(
        f"loaded splits: train={len(train_records)} validation={len(validation_records)} "
        f"test={len(test_records)}",
        flush=True,
    )
    train_graphs = [record["graph"] for record in train_records]
    vocab = build_vocab(
        train_graphs, max_token_vocab=args.max_token_vocab, max_tokens=10
    )
    token_to_id = vocab["token_to_id"]
    config = build_config(len(token_to_id))
    print(f"vocab size: {len(token_to_id)}", flush=True)

    result = train_model(
        name="full-cag-gnn",
        train_records=train_records,
        validation_records=validation_records,
        test_records=test_records,
        token_to_id=token_to_id,
        config=config,
        seed=args.seed,
        max_epochs=args.epochs,
        batch_size=args.batch_size,
        learning_rate=args.learning_rate,
        weight_decay=args.weight_decay,
        patience=args.patience,
        eval_batch_size=args.eval_batch_size,
        skip_test=args.selection_only,
    )

    if args.selection_only:
        validation_metrics = result["validation"]["metrics"]
        duration = round(time.perf_counter() - started, 2)
        print(
            f"[selection-only] val @ {result['thresholds']['high_min']}: "
            f"accuracy={validation_metrics['accuracy']:.4f} "
            f"precision={validation_metrics['precision']:.4f} "
            f"recall={validation_metrics['recall']:.4f} "
            f"f1={validation_metrics['f1']:.4f} "
            f"roc_auc={validation_metrics['roc_auc']:.4f} "
            f"pr_auc={validation_metrics['pr_auc']:.4f} "
            f"brier={validation_metrics['brier']:.4f} "
            f"best_epoch={result['training']['best_epoch']} "
            f"epochs_run={result['training']['epochs_run']} "
            f"thresholds={result['thresholds']} ({duration}s)",
            flush=True,
        )
        return 0

    ablation_ast_only: dict[str, Any] | None = None
    if args.run_ablation:
        print("running optional AST-only ablation (ast edges only)", flush=True)
        ablation_records = {
            split_name: [
                {**record, "graph": ast_only_graphs([record["graph"]])[0]}
                for record in records
            ]
            for split_name, records in (
                ("train", train_records),
                ("validation", validation_records),
                ("test", test_records),
            )
        }
        ablation_result = train_model(
            name="ast-only-ablation",
            train_records=ablation_records["train"],
            validation_records=ablation_records["validation"],
            test_records=ablation_records["test"],
            token_to_id=token_to_id,
            config=config,
            seed=args.seed,
            max_epochs=args.epochs,
            batch_size=args.batch_size,
            learning_rate=args.learning_rate,
            weight_decay=args.weight_decay,
            patience=args.patience,
            eval_batch_size=args.eval_batch_size,
        )
        ablation_metrics = ablation_result["test"]["metrics"]
        ablation_ast_only = {
            "accuracy": float(ablation_metrics["accuracy"]),
            "f1": float(ablation_metrics["f1"]),
            "roc_auc": float(ablation_metrics["roc_auc"]),
        }
    result["ablation_ast_only"] = ablation_ast_only

    metrics_payload = export_artifact(
        artifact_dir=args.artifact_dir,
        result=result,
        vocab=vocab,
        config=config,
        preprocessing=preprocessing,
        dataset=dataset,
    )

    duration = round(time.perf_counter() - started, 2)
    log_payload = {
        "schema_version": 1,
        "model_version": MODEL_VERSION,
        "duration_seconds": duration,
        "config": config,
        "thresholds": result["thresholds"],
        "training_history": result["training"]["history"],
        "validation": metrics_payload["validation"],
        "test": metrics_payload["test"],
        "error_analysis": result["error_analysis"],
        "ablation_ast_only": ablation_ast_only,
        "artifact_dir": str(args.artifact_dir.relative_to(REPO_ROOT))
        if args.artifact_dir.is_relative_to(REPO_ROOT)
        else str(args.artifact_dir),
    }
    write_json(LOGS_DIR / "training-log.json", log_payload)

    test_metrics = metrics_payload["test"]["metrics"]
    print(
        f"test @ {result['thresholds']['high_min']}: "
        f"accuracy={test_metrics['accuracy']:.4f} precision={test_metrics['precision']:.4f} "
        f"recall={test_metrics['recall']:.4f} f1={test_metrics['f1']:.4f} "
        f"roc_auc={test_metrics['roc_auc']:.4f} pr_auc={test_metrics['pr_auc']:.4f} "
        f"brier={test_metrics['brier']:.4f}",
        flush=True,
    )
    print(f"artifact written to {args.artifact_dir} in {duration}s", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
