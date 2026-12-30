# W6 — Evaluation Report: CAG-GNN v1

- Model version: `cag-gnn-v1`
- Evaluation date: 2026-12-28 (re-calibrated and re-evaluated 2026-12-30)
- Artifact: `ml/artifacts/cag-gnn-v1/`
- Metric source of truth: `ml/artifacts/cag-gnn-v1/metrics.json` (numbers in this report, `metrics.json`, `model-card.json` and `docs/model-card.md` agree).

## 1. Summary

`cag-gnn-v1` is a compact pure-PyTorch relation-aware GIN over CodeGuardian's
statement-level control-attention graph (CAG). It produces a function-level
**security-defect risk probability** after scalar temperature scaling fitted on
validation (`T = 3.894711`; `p = sigmoid(logit / T)`), a three-band risk label
(`low`, `medium`, `high`) and a normalized attention weight per graph node.

On the held-out grouped test split (900 functions, touched once after
validation-only calibration and threshold selection) the model reaches
**ROC-AUC 0.5311** (95% bootstrap CI 0.4910–0.5678) and **PR-AUC 0.4707**
(95% CI 0.4261–0.5257) — near random ranking for this dataset slice. At the
validation-selected threshold `0.47` it reaches accuracy **0.5078** (95% CI
0.4744–0.5389), precision 0.4523, recall 0.5491 and F1 0.4960 (95% CI
0.4529–0.5343). That is below both the majority-class baseline (accuracy
0.5589) and a deterministic bag-of-tokens logistic baseline (accuracy 0.5211,
ROC-AUC 0.5218). The attention weights are valid and stable (they sum to 1 per
function), but the learned signal is weak; this is reported honestly and the
artifact must be treated as a research/demonstration prototype, not a
vulnerability detector.

## 2. Dataset provenance and licence

- Dataset: **Devign / CodeXGLUE defect-detection** (C/C++ functions from FFmpeg
  and QEMU with binary function-level security-defect labels).
- Source page: <https://github.com/microsoft/CodeXGLUE/tree/main/Code-Code/Defect-detection>
- Download URL: <https://drive.google.com/uc?id=1x6hoF7G-tSYxg8AFybggypLZgMGDNHfF&export=download>
- Mirror: <https://huggingface.co/datasets/google/code_x_glue_cc_defect_detection>
- Access date: 2026-12-28
- Raw file: `ml/data/raw/function.json` (61,532,917 bytes, 27,318 records),
  SHA-256 `0a3b2d561dc6280e53795886ede727d0045c016d083905ba3e9ce384a7eab246`.
- Licence: Microsoft CodeXGLUE repository is MIT; the Hugging Face mirror tags
  the dataset as `c-uda` (custom, not further specified). Raw data is therefore
  **not redistributed** in this repository; only download/preprocess scripts,
  split manifests (ids/hashes) and the derived artifact are committed.
- Citation: Zhou et al., *Devign: Effective Vulnerability Identification by
  Learning Comprehensive Program Semantics via Graph Neural Networks*,
  NeurIPS 2019 (arXiv:1909.03496, DOI 10.48550/arXiv.1909.03496).
- Label meaning: `target = 1` means the function has a security defect in the
  Devign dataset; labels are **not** mapped to CWEs and are not a proof of
  exploitability.

## 3. Preprocessing and split counts

Pipeline (`ml/training/preprocess.py`, manifest
`ml/data/manifests/preprocessing.json`):

1. Deduplicate exact function text, then normalized text (C/C++ comments
   stripped, string/char literals preserved, whitespace collapsed). Drop
   normalized groups with conflicting labels.
2. Group by `(project, commit_id)` and split ~70/15/15 with seed 42 and greedy
   class/project balancing. Groups never cross splits.
3. Build graphs with the production `app.analysis.cag.analyze_cpp_files`
   (default `full` mode, builder version `1.0.0`, language `c`). No second graph
   builder is used.
4. Keep eligible graphs only, capped at 6,000 total (4,200 / 900 / 900),
   selected deterministically by sorted normalized hash.
5. Verify zero overlap of raw hashes, normalized hashes and groups across
   splits.

| Stage | Count |
| --- | ---: |
| Raw records | 27,318 |
| Exact duplicates dropped | 60 |
| Normalized duplicates dropped | 3 |
| Conflicting-label groups dropped (21 groups) | 42 records |
| Deduped records | 27,213 |
| Eligible before cap (train / validation / test) | 12,688 / 2,427 / 2,449 |
| Skipped — `PARSE_FAILED` | 5,745 |
| Skipped — `UNSUPPORTED_CONSTRUCT` | 3,878 |
| Skipped — `NODE_LIMIT` | 26 |
| Skipped — `CAP` | 11,564 |
| Final split — train | 4,200 |
| Final split — validation | 900 |
| Final split — test | 900 |

| Split | Records | Positive | Negative | Positive rate | Groups | FFmpeg / qemu | Avg nodes | Avg edges |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| train | 4,200 | 1,858 | 2,342 | 44.2381% | 2,076 | 1,373 / 2,827 | 21.056 | 101.974 |
| validation | 900 | 388 | 512 | 43.1111% | 851 | 318 / 582 | 26.663 | 135.106 |
| test | 900 | 397 | 503 | 44.1111% | 851 | 317 / 583 | 26.632 | 134.619 |

Leakage checks (all zero, `passed: true`):

| Check | train vs validation | train vs test | validation vs test |
| --- | ---: | ---: | ---: |
| Normalized hash overlap | 0 | 0 | 0 |
| Raw hash overlap | 0 | 0 | 0 |
| Group overlap | 0 | 0 | 0 |
| Within-split duplicate hashes | train 0 | validation 0 | test 0 |

## 4. Model and hyperparameters

- Vocabulary: top 5,000 tokens from the **training split only** plus specials
  `<PAD>`, `<UNK>`, `<STR>`, `<NUM>` (vocab size 5,004).
- Node text: up to 10 tokens per node, token embedding 32, mean-pooled over
  present tokens.
- Node-kind embedding 16; input projection to 64 (concat token + kind).
- Two relation-aware GIN layers over 6 edge types (`ast`, `cfg`, `control`,
  `data`, `dom`, `postdom`) and 12 node kinds: per-relation `index_add_` sum,
  per-relation linear map, self term, MLP, LayerNorm, residual, dropout 0.2.
- Attention pooling with one scalar score per node (stored as `attention`);
  small MLP classifier to one logit; raw probability = sigmoid(logit), then
  scalar temperature scaling `p = sigmoid(logit / T)`.
- Parameters: **242,114**; pure PyTorch CPU, no PyG, no LLM, no network at
  inference.
- Training: AdamW, loss `BCEWithLogitsLoss`, batch size 32, learning rate
  `0.0005`, weight decay `0.05`, gradient clip norm 5.0, max epochs 20, early
  stopping patience 6 on validation ROC-AUC, seed 42, deterministic algorithms,
  1 torch thread, CPU/torch 2.16.0+cpu.
- Best epoch: 6 (ran 12 epochs before early stopping), pipeline duration 73.97s
  including calibration, the AST-only ablation and export.
- Hyperparameters were selected from validation-only probes (`--selection-only`,
  which never scores the test split); the test split was evaluated once in the
  final run. No test-set tuning was performed.

### Calibration (validation only)

- Method: scalar **temperature scaling** fitted on validation raw logits only:
  `p = sigmoid(logit / T)` with `T = 3.894711`.
- Objective: minimise validation binary cross-entropy (negative log-likelihood)
  over `w = 1 / T` (Newton minimisation, clamped to `[1e-3, 1e3]`).
- Stored in `ml/artifacts/cag-gnn-v1/config.json` under `calibration`
  (`method`, `fitted_on`, `temperature`, `objective`, `formula`, `applied_in`)
  and mirrored in `metrics.json`. The artifact loader rejects configs without
  valid validation-fitted calibration metadata; `backend/app/analysis/ml/predict.py`
  (`TorchScorer`) applies the same `sigmoid(logit / T)` at inference.
- Calibration changes probability scale/log-loss only; it does not change
  ranking metrics (ROC-AUC/PR-AUC are identical before and after scaling).

### Threshold selection (validation only)

- `high_min = 0.47`: maximises **balanced accuracy** `(TPR + TNR) / 2` for
  `p >= t` on the validation threshold grid 0.01..0.99 (ties break toward higher
  positive-class F1 then the higher threshold).
- `low_max = 0.46`: on the validation grid strictly below `high_min`, maximises
  negative-class F1 for the `low` call `p < t` (ties break toward larger
  negative coverage then the lower threshold).
- Band rule: `p < 0.46` → `low`; `0.46 ≤ p < 0.47` → `medium`; `p ≥ 0.47` → `high`.
- Both thresholds and the calibration temperature were frozen on validation
  before the single test evaluation. Artifact `thresholds.json` keeps the frozen
  contract shape `{low_max, high_min, selected_on}`; objective metadata lives in
  `metrics.json` under `thresholds`.

## 5. Results

### Validation split (900 functions; calibration and thresholds selected here)

| Metric | At threshold 0.47 (selected) | At 0.5 |
| --- | ---: | ---: |
| Accuracy | 0.5311 | 0.5400 |
| Precision | 0.4643 | 0.4552 |
| Recall | 0.5696 | 0.3402 |
| F1 | 0.5116 | 0.3894 |
| ROC-AUC | 0.5295 | 0.5295 |
| PR-AUC | 0.4568 | 0.4568 |
| Brier | 0.2471 | 0.2471 |
| Confusion (TN / FP / FN / TP) | 257 / 255 / 167 / 221 | 354 / 158 / 256 / 132 |

Support: 388 positive, 512 negative, 900 total. Validation band counts at 0.47:
low 356 / medium 68 / high 476.

Validation per-project (at 0.47): FFmpeg accuracy 0.5189, F1 0.6127, ROC-AUC
0.5311 (318 functions); qemu accuracy 0.5378, F1 0.4264, ROC-AUC 0.4989 (582
functions).

Majority-class baseline (predict 0): accuracy 0.5689, precision 0.0000,
recall 0.0000, F1 0.0000, confusion 512 / 0 / 388 / 0.

### Test split (900 functions; evaluated once)

| Metric | Full CAG-GNN | Majority baseline (predict 0) | Bag-of-tokens logistic (t=0.40) | AST-only ablation |
| --- | ---: | ---: | ---: | ---: |
| Accuracy | 0.5078 | 0.5589 | 0.5211 | 0.4800 |
| Precision | 0.4523 | 0.0000 | 0.4638 | — |
| Recall | 0.5491 | 0.0000 | 0.5491 | — |
| F1 | 0.4960 | 0.0000 | 0.5029 | 0.4633 |
| ROC-AUC | 0.5311 | — | 0.5218 | 0.4901 |
| PR-AUC | 0.4707 | — | 0.4646 | — |
| Brier | 0.2471 | — | 0.3230 | — |
| Confusion (TN / FP / FN / TP) | 239 / 264 / 179 / 218 | 503 / 0 / 397 / 0 | 251 / 252 / 179 / 218 | — |

Support: 397 positive, 503 negative, 900 total.
`evaluated_once_after_threshold_selection: true`. Test band counts at 0.47:
low 341 / medium 77 / high 482.

**Bootstrap 95% confidence intervals** (percentile bootstrap, 1000 resamples,
seed 42, unit = held-out test function resampled with replacement):

| Metric | Point estimate | 95% CI |
| --- | ---: | ---: |
| Accuracy | 0.5078 | 0.4744–0.5389 |
| F1 | 0.4960 | 0.4529–0.5343 |
| ROC-AUC | 0.5311 | 0.4910–0.5678 |
| PR-AUC | 0.4707 | 0.4261–0.5257 |

All four intervals span or sit at chance level (ROC-AUC CI includes 0.50;
accuracy CI includes the majority baseline 0.5589).

**Baselines.**

- **Majority** (predict 0): accuracy 0.5589, precision/recall/F1 0.0000,
  confusion TN 503 / FP 0 / FN 397 / TP 0.
- **Bag-of-tokens logistic**: deterministic L2-regularised logistic regression
  (full-batch Adam, 400 iterations, learning rate 0.05, L2 1e-4) on binary
  presence features over the 5,004-token training vocabulary, excluding
  specials; no graph edges, node kinds or pretrained model. Thresholds selected
  on validation only (`low_max = 0.39`, `high_min = 0.40`). Validation at 0.40:
  accuracy 0.5333, F1 0.5128, ROC-AUC 0.5332, PR-AUC 0.4753. Test at selected
  0.40: accuracy 0.5211, precision 0.4638, recall 0.5491, F1 0.5029, ROC-AUC
  0.5218, PR-AUC 0.4646, Brier 0.3230. Test at 0.5: accuracy 0.5356, F1 0.4571,
  ROC-AUC 0.5218, PR-AUC 0.4646.
- **AST-only ablation** (ast edges only, all else equal): test accuracy 0.4800,
  F1 0.4633, ROC-AUC 0.4901, confirming that the other edge families carry
  essentially no transferable signal here either.

**Per-project test breakdown** (at threshold 0.47):

| Project | Functions | Positive / negative | Accuracy | Precision | Recall | F1 | ROC-AUC | PR-AUC | Brier | Bands (low / med / high) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| FFmpeg | 317 | 157 / 160 | 0.4637 | 0.4716 | 0.6879 | 0.5596 | 0.4725 | 0.4772 | 0.2541 | 64 / 24 / 229 |
| qemu | 583 | 240 / 343 | 0.5317 | 0.4348 | 0.4583 | 0.4462 | 0.5468 | 0.4599 | 0.2432 | 277 / 53 / 253 |

Both projects are near random (FFmpeg ROC-AUC 0.4725, qemu 0.5468); neither
shows a usable ranking signal.

## 6. Error analysis

- At threshold 0.47 the test split misclassifies **443 / 900** functions:
  264 false positives and 179 false negatives. The predicted band distribution
  is low 341 / medium 77 / high 482 (validation: low 356 / medium 68 / high
  476), so the calibrated probabilities cluster around 0.46–0.47 and the band
  boundaries split the split roughly in half rather than isolating defects.
- Highest-confidence false positives on test (true label 0, predicted 1):
  - `9625:1:kvm_s390_vcpu_interrupt_post_load` (qemu, 13 nodes, 54 edges) — p = 0.5806
  - `17301:1:slirp_socket_load` (qemu, 31 nodes, 138 edges) — p = 0.5756
  - `8553:1:sd_app_command` (qemu, 75 nodes, 388 edges) — p = 0.5697
  - `14509:1:g729_parse` (FFmpeg, 30 nodes, 142 edges) — p = 0.5682
  - `19691:1:adx_parse` (FFmpeg, 40 nodes, 195 edges) — p = 0.5679
- Lowest-confidence false negatives on test (true label 1, predicted 0):
  - `630:1:bdrv_get_backing_filename` (qemu, 5 nodes, 19 edges) — p = 0.3738
  - `14255:1:nbd_refresh_limits` (qemu, 4 nodes, 9 edges) — p = 0.3756
  - `5327:1:ff_mlp_calculate_parity` (FFmpeg, 10 nodes, 40 edges) — p = 0.3777
  - `3538:1:typhoon_init` (qemu, 43 nodes, 158 edges) — p = 0.3804
  - `841:1:qemu_chr_be_write` (qemu, 3 nodes, 7 edges) — p = 0.3841
- Attention is valid (sums to 1 over each graph's nodes, keys follow the graph's
  node order), but because the model's ranking signal is near random the
  attention weights should not be interpreted as explanations of a real
  vulnerability.
- Interpretation: the grouped `(project, commit_id)` split removes the large
  commit-group/identifier shortcuts that can inflate random-split Devign
  scores; what remains is close to noise for this small GNN and feature set.
  Training loss drops steadily (0.6889 → 0.4057 by epoch 12) while validation
  ROC-AUC oscillates around 0.50, i.e. the model overfits the training split.
  Temperature scaling lowers validation/test Brier from the uncalibrated
  overconfident scale to 0.2471, but cannot create ranking signal.

## 7. Limitations

- Trained on the public Devign (CodeXGLUE) dataset (FFmpeg and QEMU C/C++
  functions); labels are function-level security-defect labels without CWE
  granularity and may contain noise.
- Only C/C++ functions that parse and build a CAG graph in `full` mode are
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
- Thresholds and temperature calibration were fitted on the validation split
  only; the test split was evaluated once after both were frozen and no
  test-set tuning was performed.
- Scalar temperature scaling improves probability log-loss only; it does not
  make the near-random ranking informative, so probabilities must not be read as
  reliable defect likelihoods.
- Held-out test performance is near random (ROC-AUC 0.5311, 95% CI
  0.4910–0.5678; accuracy 0.5078, 95% CI 0.4744–0.5389), below the majority
  baseline (0.5589) and bag-of-tokens logistic baseline (0.5211); risk bands are
  a demonstration signal, not a working vulnerability detector.

## 8. Reproducing

From the repository root, using the shared CPU venv:

```powershell
$py = "C:\Users\nitin\Documents\Opencode\Prototype\backend\.venv\Scripts\python.exe"

# 1. Download and verify raw data (untracked) -> ml/data/raw/function.json
& $py ml/data/download.py

# 2. Preprocess, build CAG graphs, split, write manifests (untracked JSONL)
& $py ml/training/preprocess.py

# 3. Final training + validation calibration/threshold selection + single test eval + export
& $py ml/training/train.py --threads 1 --run-ablation

# 4. Tests
Set-Location backend
& $py -m pytest tests/ml -q
```

See `docs/handoffs/W6.md` for the exact artifact checksums and test results.
