# Model Card — CodeGuardian AI CAG-GNN v1

This document mirrors `ml/artifacts/cag-gnn-v1/model-card.json` (schema
`model-card-1`); the JSON is the machine-readable source of truth and is served
by `GET /meta/model-card`.

## Identity

- **model_version**: `cag-gnn-v1`
- **title**: CodeGuardian AI CAG-GNN v1 — function-level security-defect risk scorer
- **summary**: Pure-PyTorch relation-aware graph neural network over
  statement-level control-attention graphs (CAG) built from C/C++ functions. It
  outputs a risk probability after scalar temperature scaling fitted on
  validation (`T = 3.894711`; `p = sigmoid(logit / T)`) and node attention
  weights for security-defect risk; it is a research prototype trained on the
  Devign (CodeXGLUE) dataset and is not a per-CWE detector or proof of
  exploitability. On the held-out test split performance is near random
  (ROC-AUC 0.5311, PR-AUC 0.4707, accuracy 0.5078 vs majority-class 0.5589);
  treat risk bands as demonstration signals only.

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
| selected_threshold | 0.47 |

## Calibration and thresholds

- **Calibration**: scalar temperature scaling fitted on validation logits only
  (`T = 3.894711`), minimising validation binary cross-entropy of
  `p = sigmoid(logit / T)`. The temperature is stored in
  `ml/artifacts/cag-gnn-v1/config.json` under `calibration` and applied by
  `backend/app/analysis/ml/predict.py` at inference.
- **Thresholds** (selected on validation only; stored in `thresholds.json`):
  `low_max = 0.46`, `high_min = 0.47`.
  - `high_min = 0.47` maximises balanced accuracy `(TPR + TNR) / 2` on the
    validation threshold grid 0.01..0.99; ties break toward higher
    positive-class F1 then the higher threshold.
  - `low_max = 0.46` maximises negative-class F1 on the validation grid strictly
    below `high_min`; ties break toward larger negative coverage then the lower
    threshold.
- **Band rule**: `p < 0.46` → `low`; `0.46 ≤ p < 0.47` → `medium`;
  `p ≥ 0.47` → `high`.

## Evaluation

Evaluated on the held-out **test** split (900 functions), once after
validation-only calibration and threshold selection.

| Metric | Value |
| --- | ---: |
| accuracy | 0.5078 |
| precision | 0.4523 |
| recall | 0.5491 |
| f1 | 0.4960 |
| roc_auc | 0.5311 |
| pr_auc | 0.4707 |
| brier | 0.2471 |
| confusion_matrix | TN 239 / FP 264 / FN 179 / TP 218 |

- **bootstrap 95% CIs** (1000 resamples, seed 42, unit = held-out test
  function, percentile bootstrap):
  - accuracy 0.4744–0.5389
  - F1 0.4529–0.5343
  - ROC-AUC 0.4910–0.5678
  - PR-AUC 0.4261–0.5257
- **baseline_majority** (predict 0): accuracy 0.5589, F1 0.0000
- **baseline_bag_of_tokens_logistic** (validation-selected threshold 0.40):
  accuracy 0.5211, F1 0.5029, ROC-AUC 0.5218, PR-AUC 0.4646; at threshold 0.5:
  accuracy 0.5356, F1 0.4571.
- **ablation_ast_only**: accuracy 0.4800, F1 0.4633, ROC-AUC 0.4901
- **test band counts**: low 341 / medium 77 / high 482.

Free-text summary: ranking quality is near random on this grouped split
(ROC-AUC 0.5311, 95% CI 0.4910–0.5678); accuracy 0.5078 (95% CI
0.4744–0.5389) is below the majority-class baseline (0.5589) and the
bag-of-tokens logistic baseline (0.5211). See `docs/evaluation-report.md` for
the full analysis.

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
- Risk thresholds (`low_max = 0.46`, `high_min = 0.47`) were selected on the
  validation split only: `high_min` maximises balanced accuracy and `low_max`
  maximises negative-class F1 below `high_min`. Scalar temperature calibration
  (`T = 3.894711`) was also fitted on validation logits only; the test split was
  evaluated once after both were frozen.
- Scalar temperature scaling improves probability log-loss only; it does not
  make the near-random ranking informative, so probabilities must not be read as
  reliable defect likelihoods.
- Measured held-out test performance is near random: ROC-AUC 0.5311 (95%
  bootstrap CI 0.4910–0.5678), PR-AUC 0.4707 (95% CI 0.4261–0.5257), accuracy
  0.5078 (95% CI 0.4744–0.5389), F1 0.4960 (95% CI 0.4529–0.5343). Accuracy is
  below the majority-class baseline (0.5589) and the bag-of-tokens logistic
  baseline (0.5211); treat risk bands as a demonstration signal rather than a
  working vulnerability detector. Per-project (FFmpeg/QEMU) results and baseline
  details are in `metrics.json`.

## Citation

- Zhou et al., *Devign: Effective Vulnerability Identification by Learning
  Comprehensive Program Semantics via Graph Neural Networks*, NeurIPS 2019.
  DOI: 10.48550/arXiv.1909.03496
