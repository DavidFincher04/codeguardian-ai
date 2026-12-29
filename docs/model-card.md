# Model Card — CodeGuardian AI CAG-GNN v1

This document mirrors `ml/artifacts/cag-gnn-v1/model-card.json` (schema
`model-card-1`); the JSON is the machine-readable source of truth and is served
by `GET /meta/model-card`.

## Identity

- **model_version**: `cag-gnn-v1`
- **title**: CodeGuardian AI CAG-GNN v1 — function-level security-defect risk scorer
- **summary**: Pure-PyTorch relation-aware graph neural network over
  statement-level control-attention graphs (CAG) built from C/C++ functions. It
  outputs a calibrated-style risk probability and node attention weights for
  security-defect risk; it is a research prototype trained on the Devign
  (CodeXGLUE) dataset and is not a per-CWE detector or proof of exploitability.

## Intended use

Research and demonstration of function-level security-defect risk scoring on
C/C++ CAG graphs inside CodeGuardian AI, to help prioritise manual review
alongside static-analysis findings.

## Out-of-scope use

Not for vulnerability detection claims, CWE classification, exploitability
proof, automated blocking, compliance or any production security decision.

## Dataset

- **name**: Devign / CodeXGLUE defect-detection dataset (C/C++ functions from
  FFmpeg and QEMU)
- **source**: <https://github.com/microsoft/CodeXGLUE/tree/main/Code-Code/Defect-detection>
  (Google Drive download; mirror
  <https://huggingface.co/datasets/google/code_x_glue_cc_defect_detection>;
  accessed 2026-12-28)
- **license**: MIT (Microsoft CodeXGLUE repository); Hugging Face mirror
  metadata lists `c-uda`. Raw data is not redistributed in this repository.
- **label_definition**: Binary function-level label from Devign: 1 = function
  has a security defect (`target=1`), 0 = no security defect. Labels are not
  mapped to specific CWEs.
- **caveat**: Synthetic crowd/commit-derived labels from FFmpeg and QEMU,
  imbalanced and dominated by a few large commit groups; only functions that
  parse and build a CAG in full mode are eligible. Metrics are measured on a
  held-out grouped test split and must not be read as real-world vulnerability
  detection accuracy.
- **counts**: raw 27,318; deduped 27,213; eligible 6,000; skipped 21,213;
  train 4,200; validation 900; test 900.

## Graph

- **mode**: `full`
- **builder_version**: `1.0.0`
- **node_kinds**: `entry`, `exit`, `declaration`, `assignment`, `call`, `if`,
  `loop`, `switch`, `return`, `jump`, `block-other`, `expression-other`
- **edge_types**: `ast`, `cfg`, `control`, `data`, `dom`, `postdom`
- **caveat**: Statement-level CAG-inspired graph with 12 node kinds and 6
  directed edge families (ast, cfg, control, data, dom, postdom). It approximates
  the Devign/CAG program semantics with a supported C subset; unsupported
  constructs are skipped and pointer/field/array data flow is conservatively
  omitted.

## Training

| Field | Value |
| --- | --- |
| seed | 42 |
| epochs | 12 |
| batch_size | 32 |
| learning_rate | 0.0005 |
| parameters | 242,114 |
| hardware | CPU (AMD64, 1 torch threads), torch 2.16.0+cpu |
| selected_threshold | 0.09 |

## Evaluation

Evaluated on the held-out **test** split (900 functions), once after
validation-only threshold selection.

| Metric | Value |
| --- | ---: |
| accuracy | 0.4422 |
| precision | 0.4416 |
| recall | 1.0000 |
| f1 | 0.6127 |
| roc_auc | 0.5311 |
| pr_auc | 0.4707 |
| brier | 0.2633 |
| confusion_matrix | TN 1 / FP 502 / FN 0 / TP 397 |

- **baseline_majority**: accuracy 0.5589, f1 0.0000
- **ablation_ast_only**: accuracy 0.4411, f1 0.6122, roc_auc 0.4901

Free-text summary: ranking quality is near random on this grouped split
(ROC-AUC 0.5311); at threshold 0.09 the model predicts high risk for 899 of 900
test functions. See `docs/evaluation-report.md` for the full analysis.

## Limitations

- Trained on the public Devign (CodeXGLUE) dataset (FFmpeg and QEMU C/C++
  functions); labels are function-level security-defect labels without CWE
  granularity and may contain noise.
- Only C/C++ functions that parse and build a CAG graph in full mode are
  eligible; parse failures, unsupported constructs and oversized functions are
  skipped (see preprocessing manifest).
- Splits are grouped by `(project, commit_id)` with a fixed seed and capped at
  6,000 functions; measured performance describes this dataset slice, not
  arbitrary real-world C/C++ code.
- CAG risk scores are statistical signals for prioritisation alongside static
  analysis; they are not proof that a vulnerability exists or is exploitable,
  and must not be used as the sole basis for security decisions.
- The model uses a compact pure-PyTorch implementation (token/kind embeddings,
  two relation-aware GIN layers, attention pooling) with no pretrained code
  model or LLM; graph mode is `full` but omits pointer/field/array data flow.
- Threshold bands were selected on the validation split only; the test split was
  evaluated once and no test-set tuning was performed.
- Measured performance on the held-out test split is near random (ROC-AUC
  0.5311, PR-AUC 0.4707): at the validation-selected threshold 0.09 the model
  labels 899 of 900 test functions high risk (accuracy 0.4422, below the
  majority-class baseline accuracy of 0.5589). Treat the risk score as a
  demonstration signal only, not a working vulnerability detector.

## Citation

- Zhou et al., *Devign: Effective Vulnerability Identification by Learning
  Comprehensive Program Semantics via Graph Neural Networks*, NeurIPS 2019.
  DOI: 10.48550/arXiv.1909.03496
