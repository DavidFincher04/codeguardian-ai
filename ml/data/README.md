# W6 ML data pipeline

The W6 dataset is derived from the public **Devign / CodeXGLUE defect-detection**
dataset (C/C++ functions from FFmpeg and QEMU with binary security-defect labels).
Raw and processed data stay under git-ignored directories (`ml/data/raw/`,
`ml/data/processed/`); only scripts, manifests and the small trained artifact are
committed.

## Provenance

See `ml/data/manifests/dataset.json` for the verified source URL, access date
(2026-12-28), byte size and SHA-256 checksum:

- Source page: <https://github.com/microsoft/CodeXGLUE/tree/main/Code-Code/Defect-detection>
- Download: <https://drive.google.com/uc?id=1x6hoF7G-tSYxg8AFybggypLZgMGDNHfF&export=download>
- Local raw file: `ml/data/raw/function.json` (27,318 records; untracked)
- SHA-256: `0a3b2d561dc6280e53795886ede727d0045c016d083905ba3e9ce384a7eab246`
- Licence: Microsoft CodeXGLUE repository is MIT; the Hugging Face mirror tags the
  dataset as `c-uda`. Raw data is therefore not redistributed in this repository.
- Citation: Zhou et al., *Devign: Effective Vulnerability Identification by Learning
  Comprehensive Program Semantics via Graph Neural Networks*, NeurIPS 2019
  (<https://doi.org/10.48550/arXiv.1909.03496>).

## Reproduce

Run from the repository root with the shared Python environment:

```powershell
# 1. Download raw data (verifies size, re-hashes; skipped if already present)
& "C:\Users\nitin\Documents\Opencode\Prototype\backend\.venv\Scripts\python.exe" ml/data/download.py

# 2. Preprocess: dedupe, grouped split, build CAG graphs, leakage checks
& "C:\Users\nitin\Documents\Opencode\Prototype\backend\.venv\Scripts\python.exe" ml/training/preprocess.py
```

`preprocess.py` uses the production builder
`app.analysis.cag.analyze_cpp_files` in default `full` mode, one graph per raw
entry, capped at 6,000 eligible functions (4,200 train / 900 validation / 900
test). Splits are grouped by `(project, commit_id)` with seed 42 so no commit
group crosses a split.

## Outputs

| Path | Committed | Contents |
|---|---|---|
| `ml/data/manifests/dataset.json` | yes | Source URL, licence notes, checksum, raw summary |
| `ml/data/manifests/preprocessing.json` | yes | Counts at every stage, split balance, leakage checks |
| `ml/data/manifests/splits/{train,validation,test}.json` | yes | Ids, hashes, labels and group ids only |
| `ml/data/processed/splits/*.jsonl` | no | Full graph records used by training |
| `ml/data/raw/function.json` | no | Raw Devign data |

## Current measured counts

From `ml/data/manifests/preprocessing.json`:

- raw 27,318; deduped 27,213; eligible 6,000; skipped 21,213
  (CAP 11,564, PARSE_FAILED 5,745, UNSUPPORTED_CONSTRUCT 3,878, NODE_LIMIT 26)
- train 4,200 (1,858 positive / 44.24%, 2,076 groups; FFmpeg 1,373 / qemu 2,827);
  validation 900 (388 positive / 43.11%, 851 groups; FFmpeg 318 / qemu 582);
  test 900 (397 positive / 44.11%, 851 groups; FFmpeg 317 / qemu 583)
- leakage checks: raw-hash, normalized-hash and group overlap across splits are
  all 0; within-split duplicate hashes are 0.
