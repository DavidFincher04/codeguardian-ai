# Analyzer, CAG, ML and configuration contract — frozen by W0

Source of truth: `docs/workstreams.md` §2.5–2.6 and `docs/product-plan.md` §5. Code:
`backend/app/analysis/{sast,cag,ml}/`, `backend/app/core/config.py`, `.env.example`.
Signatures and dataclasses are frozen; W4/W5/W6 replace internals behind them, and W3 codes only
against these interfaces.

## SAST — `app.analysis.sast` (owner W4)

`app/analysis/sast/types.py` defines frozen dataclasses `SourceFile(id, filename, language,
content)`, `RawFinding(...)` (with `metadata: dict[str, Any] = field(default_factory=dict)`),
`AnalysisDiagnostic(code, severity, message, file_id=None, filename=None, details=None)`,
`ToolStatus(rerun, ok, version, error)` and `SastOutcome(findings, diagnostics, tools,
findings_capped=False)`.

```python
def run_sast(files: Sequence[SourceFile], workdir: Path) -> SastOutcome: ...
```

- `tools` keys are exactly `"bandit"` and `"semgrep"` (rerun flag, ok, version, error).
- Returns normalized findings ordered by severity then `start_line`, capped at 200 with a
  `FINDINGS_CAPPED` diagnostic; W3 inserts them as-is.
- `workdir` is an empty per-scan temp directory owned by W3; W4 writes files to
  `workdir/<file.id>/<basename>`, uses fixed argument lists and no shell, 45 s timeout per
  tool, and never executes submitted code.
- Python files go to Bandit only. JS/TS/C/C++ files go to one Semgrep invocation with
  `--config <bundled rules dir> --json --metrics=off --disable-version-check`.
- Missing binary, crash, timeout or invalid JSON becomes an error diagnostic plus
  `ToolStatus(ok=False)`; `run_sast` never raises for these.
- Diagnostic codes: `TOOL_MISSING`, `TOOL_TIMEOUT`, `TOOL_FAILED`, `TOOL_OUTPUT_INVALID`,
  `FINDINGS_CAPPED`, `UNSUPPORTED_LANGUAGE`.
- Every finding has non-empty `title`, `message`, `explanation`, `remediation`; `cwe` comes from
  rule metadata or is `None` (never invented).

**W0 placeholder:** `run_sast` returns no findings, a `TOOL_MISSING` error diagnostic for each
tool, and both tool statuses `ok=False`.

## CAG — `app.analysis.cag` (owner W5)

```python
CAG_SCHEMA_VERSION = "cag-json-1"
CAG_BUILDER_VERSION = "1.0.0"    # W0 placeholder: "0.0.0"; W5 sets the real version
CAG_DEFAULT_MODE = "full"

@dataclass(frozen=True)
class CagFile: file_id: str; filename: str; language: str; content: str

@dataclass(frozen=True)
class CagWarning: code: str; message: str

@dataclass
class CagFunctionResult:
    file_id: str; filename: str; function_name: str; start_line: int; end_line: int
    status: str                    # "ok" | "skipped" | "failed"
    graph: dict[str, Any] | None   # CagGraph when status == "ok"
    warnings: list[CagWarning]

def analyze_cpp_files(files: Sequence[CagFile], max_functions: int | None = None) -> list[CagFunctionResult]: ...
```

- Inputs are only `c`/`cpp`; other languages are ignored. Returns every top-level/namespace
  function definition in file order (methods included when parseable).
- Never raises for malformed/unsupported source: per-function failures become `skipped` /
  `failed` with warnings.
- `status="ok"` means the graph was built. Graph output obeys `CagGraph` (see `api.md`), with all
  six `edge_counts` keys zero-filled even in `lite` mode. W5 does not set `attention`.
- `max_functions` caps the number of `status="ok"` results (W3 passes `MAX_CAG_FUNCTIONS=30`);
  remaining functions are `skipped` with `FUNCTION_LIMIT`.
- Warning codes: `PARSE_FAILED`, `NO_FUNCTION_BODY`, `UNSUPPORTED_CONSTRUCT`,
  `NODE_LIMIT` (>300 nodes), `EDGE_LIMIT` (>4000 edges), `CONSTRUCTION_FAILED`,
  `FUNCTION_LIMIT`.
- Graph semantics per product plan §5.2–5.3: statement-level nodes (12 node kinds), six typed
  directed edge families (`ast`, `cfg`, `control`, `data`, `dom`, `postdom`), syntactic
  `ENTRY`/`EXIT` nodes, tokens ≤10 with `<STR>`/`<NUM>` normalization, C subset with unsupported
  constructs skipped, Gate A fallback drops `data` edges and labels every graph `mode="lite"`.
- W5 does not write to the database; W3 adds `attention` and computes `top_nodes`.

**W0 placeholder:** exports constants (`CAG_BUILDER_VERSION = "0.0.0"`), dataclasses and
`analyze_cpp_files(...) -> []`.

## ML inference — `app.analysis.ml` (owner W6)

```python
@dataclass(frozen=True)
class GraphInput: key: str; graph: Mapping[str, Any]   # key = function_analyses.id
@dataclass(frozen=True)
class MlScore:
    key: str; risk_probability: float; risk_band: str   # low | medium | high
    attention: dict[str, float]                          # node_id -> weight, sums to ~1.0
    model_version: str
class ModelUnavailable(RuntimeError): ...
@dataclass(frozen=True)
class ArtifactStatus: ok: bool; model_version: str | None; detail: str | None = None
class Scorer(Protocol):
    model_version: str
    def score_graphs(self, inputs: Sequence[GraphInput]) -> list[MlScore]: ...

def load_scorer(artifact_dir: Path) -> Scorer: ...            # raises ModelUnavailable
def artifact_status(artifact_dir: Path) -> ArtifactStatus: ...
```

- `artifact_dir` is `MODEL_ARTIFACT_DIR` (`ml/artifacts/cag-gnn-v1/`). `load_scorer` validates
  `manifest.json` SHA-256 hashes for `model.pt`, `vocab.json`, `config.json`, `thresholds.json`;
  any missing/corrupt/mismatched file raises `ModelUnavailable` with a safe message.
- `score_graphs` preserves order and keys, runs under `torch.inference_mode()` in eval mode,
  never raises for a valid graph, and returns `risk_band` from `thresholds.json`.
- W3 behaviour: `load_scorer` once per scan. On `ModelUnavailable`: score nothing, store built
  graphs with `attention` null, functions `skipped` with diagnostic `MODEL_UNAVAILABLE`, scan
  `partial` if any graph exists. A graph the scorer rejects makes that function `failed`
  (`SCORE_FAILED`) without failing the scan.

### Artifact layout — `ml/artifacts/cag-gnn-v1/`

| File | Contract |
|---|---|
| `model.pt` | PyTorch `state_dict` only (tensors), loadable with `torch.load(..., map_location="cpu", weights_only=True)`; model class in `app/analysis/ml/model.py` |
| `vocab.json` | `{"schema_version": 1, "specials": ["<PAD>", "<UNK>", "<STR>", "<NUM>"], "token_to_id": {token: int}}` |
| `config.json` | model hyperparameters and ordered `node_kinds` / `edge_types` lists |
| `thresholds.json` | `{"low_max": number, "high_min": number, "selected_on": "validation"}`; `p < low_max → low`, `low_max ≤ p < high_min → medium`, `p ≥ high_min → high` |
| `metrics.json` | validation/test metrics, confusion matrices, baselines, split counts (same numbers as `docs/evaluation-report.md`) |
| `model-card.json` | object matching `ModelCard` (`api.md`/`types.ts`) |
| `manifest.json` | `{"artifact_version": "cag-gnn-v1", "files": {"model.pt": "<sha256>", ...}}` for the four required files |

`ModelCard` schema: `schema_version: "model-card-1"`, `model_version`, `title`, `summary`,
`intended_use`, `out_of_scope_use`, `dataset{name, source, license, label_definition, caveat,
counts{raw, deduped, eligible, skipped, train, validation, test}}`, `graph{mode, builder_version,
node_kinds, edge_types, caveat}`, `training{seed, epochs, batch_size, learning_rate, parameters,
hardware, selected_threshold}`, `evaluation{split:"test", metrics{accuracy, precision, recall,
f1, roc_auc, pr_auc, brier, confusion_matrix{tn, fp, fn, tp}}, baseline_majority{accuracy, f1},
ablation_ast_only{accuracy, f1, roc_auc} | null}`, `limitations: string[]`,
`citation{paper, doi}`.

**W0 placeholder:** `load_scorer` raises `ModelUnavailable("model artifact not available")`;
`artifact_status` returns `ArtifactStatus(ok=False, model_version=None, detail="not
implemented")`. No artifact is committed by W0; `ml/artifacts/cag-gnn-v1/` is NOT git-ignored so
W6 can commit the trained artifact.

## Configuration — `backend/app/core/config.py` (owner W2)

`Settings` (pydantic-settings) reads environment variables with safe development defaults;
`.env.example` lists every variable with placeholders.

| Variable | Default (dev) | Meaning |
|---|---|---|
| `ENV` | `development` | `development`, `test`, `production` |
| `DATABASE_URL` | `postgresql+psycopg://codeguardian:codeguardian@localhost:5432/codeguardian` | SQLAlchemy URL; Neon needs `?sslmode=require` |
| `JWT_SECRET` | `dev-change-me` | HS256 signing key (production must set random 32+ chars) |
| `COOKIE_SECURE` | `false` | `true` in production; forced true when `ENV=production` |
| `SESSION_TTL_HOURS` | `168` | Cookie/JWT lifetime |
| `RATE_LIMIT_ENABLED` | `true` | Tests may set `false` |
| `LOG_LEVEL` | `INFO` | Logging level |
| `FRONTEND_DIST_DIR` | `../frontend/dist` | Built SPA directory served by FastAPI |
| `MODEL_ARTIFACT_DIR` | `../ml/artifacts/cag-gnn-v1` | Model artifact directory |
| `SEMGREP_RULES_DIR` | `./rules/semgrep` | Bundled local Semgrep rules |
| `EXPLANATIONS_DIR` | `./rules/explanations` | Explanation templates |
| `SEMGREP_BIN` | `semgrep` | Semgrep executable |
| `MAX_TOTAL_BYTES` | `1048576` | Total accepted text per scan |
| `MAX_FILES` | `20` | Files per scan |
| `MAX_FINDINGS` | `200` | Stored findings per scan |
| `MAX_CAG_FUNCTIONS` | `30` | Functions built/scored per scan |
| `TOOL_TIMEOUT_SECONDS` | `45` | Per-tool timeout |
| `ENGINE_VERSION` | `0.1.0` | Stored on scans; bump with releases |
| `DEMO_USER_EMAIL` / `DEMO_USER_PASSWORD` | unset (`None`) | Only used by `backend/scripts/seed_demo.py` |

Relative path defaults resolve against the `backend/` directory when running locally and against
`/app/backend` in Docker. W1 owns Docker env values.

## Shared fixtures (`fixtures/`)

- `fixtures/sample-project/`: `vulnerable.py` (eval, subprocess `shell=True`, hardcoded
  password, md5, `pickle.loads`), `app.js` (eval, innerHTML, hardcoded secret, weak hash),
  `buffer.c` (strcpy, gets, sprintf + CAG-suitable functions), `safe.c` (clean), `utils.ts`
  (TS eval/innerHTML rule case). Never executed/compiled; no real secrets or malware.
- JSON fixtures (all validated by `backend/tests/smoke/test_skeleton.py`):
  `sample-scan.json` (`ScanListItem`), `sample-scan-detail.json` (`ScanDetail`),
  `sample-findings.json` (`Page<Finding>`, 9 findings), `sample-functions.json`
  (`FunctionList`, scored/skipped mix with `top_nodes`), `sample-graph.json` (`FunctionGraph`
  wrapping a `CagGraph` with all 12 node kinds and all 6 edge types),
  `sample-report.json` (`ScanReport`), `sample-model-card.json` (`ModelCard` + top-level
  `"fixture": true` marker with fake numbers), `sample-analytics.json` (`AnalyticsSummary`).
