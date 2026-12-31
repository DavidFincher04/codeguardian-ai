# CodeGuardian AI — Architecture

- Status: `prototype-v0.2` (post-release hardening, 2026-12-31; initial W12 integration `prototype-v0.1`, 2026-12-29)
- Scope: the system that is actually implemented in this repository. Contracts are frozen in
  [`docs/contracts/`](contracts/) and [`docs/workstreams.md`](workstreams.md); decisions taken
  during integration are in [`docs/contracts/DECISIONS.md`](contracts/DECISIONS.md).

## 1. System context

CodeGuardian AI is a single-container web application with three layers:

1. **SAST** — Bandit (Python) and Semgrep OSS with 18 local rules (JavaScript/TypeScript and
   C/C++). Deterministic, no network, no registry rules.
2. **CAG-inspired GNN** — a statement-level Control-Attention Graph builder for C/C++ and the
   `cag-gnn-v1` pure-PyTorch scorer (function-level security-defect risk band + node attention).
3. **Deterministic results and reports** — stored findings/functions/graphs/summaries served by
   the API, rendered by the React workspace, and exported as JSON or self-contained HTML.

No LLM, paid API, code execution, Redis/Celery, or second application container is used.

```
┌────────────────────────────────────────────────────────────────────────────────────┐
│ Single container (docker/Dockerfile, non-root appuser, one Uvicorn process)         │
│                                                                                    │
│  FastAPI app (backend/app/main.py)                                                 │
│   ├─ middleware: request id, security headers, error envelope                      │
│   ├─ /api/v1/auth · /health · /scans · /analytics · /meta · scan-scoped subroutes  │
│   ├─ SPA static serving from FRONTEND_DIST_DIR (non-API fallback; /api/* → 404)    │
│   ├─ lifespan: mark_stale_scans_failed() → start_worker(); shutdown stop_worker()  │
│   └─ in-process worker: queue.Queue[str] + one daemon thread (one scan at a time)  │
│                                                                                    │
│  Analysis modules (backend/app/analysis/)                                          │
│   ├─ sast/   runner (fixed argv, shell=False, timeout, allow-listed env, temp dir) │
│   │          bandit_adapter, semgrep_adapter, explanations, language detection     │
│   ├─ cag/    tree-sitter-cpp parser → statement-level CAG (full / lite fallback)   │
│   └─ ml/     artifact manifest verification → TorchScorer (CPU, inference_mode)    │
│                                                                                    │
│  Services (backend/app/services/)                                                  │
│   auth, ownership, scan_validation, scan_service, summary_service, findings,       │
│   functions, report_service, analytics_service, meta_service, health_service      │
│  Reports (backend/app/reports/) builder, normalize, HTML/JSON renderer             │
└───────────────┬──────────────────────────────────────────────┬─────────────────────┘
                │ SQLAlchemy 2 (psycopg)                       │ subprocess (fixed argv)
                ▼                                              ▼
        PostgreSQL 16                                   bandit, semgrep CLIs
        users, scans, findings, functions, function_graphs
```

## 2. Components and modules

### 2.1 Frontend SPA (`frontend/src/`)

- **Stack:** React 18, TypeScript, Vite 5, React Router 6, TanStack Query 5, CodeMirror 6,
  Cytoscape 3. Built to `frontend/dist` and served by FastAPI (same origin, no CORS).
- **Routes** (`frontend/src/app/router.tsx`):
  - Public layout: `/` (landing), `/login`, `/register` (guest-only), `/methodology`, `*` (not found).
  - Protected layout (`ProtectedRoute` + `AppShell`): `/app` (dashboard), `/app/scan/new`,
    `/app/scans/:id` (workspace), `/app/scans/:id/graph` (Graph Explorer).
- **API layer** (`frontend/src/lib/api/`): typed client matching `docs/contracts/api.md` and
  `frontend/src/lib/api/types.ts`; all requests use `credentials: "include"` and the session
  cookie (no tokens in JS storage). Errors are parsed from the shared error envelope.
- **Feature folders** (`frontend/src/features/`): `auth`, `landing`, `dashboard`, `scan-intake`,
  `workspace` (shell, overview, polling), `findings` (filters, detail, code viewer), `functions`,
  `graph` (Cytoscape canvas, table fallback, inspector, filters), `report` (JSON download,
  printable HTML, print-to-PDF via browser), `methodology` (model card, rules summary).
- **Build splitting** (`frontend/vite.config.ts`): `manualChunks` separates `react-vendor`,
  `codemirror-core` (+ language chunks), `cytoscape` and app code; largest chunk 451.96 kB, no
  Vite >500 kB warning. Route-level `React.lazy` was tried and reverted (it broke the polling
  fake-timer test in `ScanWorkspacePage.test.tsx`).

### 2.2 API (`backend/app/api/v1/`, `backend/app/main.py`)

All routers are included under `/api/v1` by `create_app()`:

| Router | Prefix | Representative endpoints |
|---|---|---|
| `auth` | `/auth` | `POST /register`, `POST /login`, `POST /logout`, `GET /me` |
| `health` | `/health` | `GET /health` (no auth; per-dependency probes) |
| `scans` | `/scans` | `POST /scans` (multipart only), `GET /scans`, `GET /scans/{id}`, `GET /scans/{id}/files`, `DELETE /scans/{id}` |
| `findings` | `/scans/{scan_id}` | `GET /findings` (filters + pagination) |
| `functions` | `/scans/{scan_id}` | `GET /functions`, `GET /functions/{function_id}/graph` |
| `reports` | `/scans` | `GET /scans/{id}/report?format=json|html` |
| `analytics` | `/analytics` | `GET /summary` (user-scoped) |
| `meta` | `/meta` | `GET /model-card` |

Cross-cutting behaviour in `main.py`:

- **Request id** `X-Request-Id` on every response; structured logs never include passwords,
  cookies, tokens, full source or secrets; stack traces stay server-side.
- **Security headers** on every response: `Content-Security-Policy` (`default-src 'self';
  script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self';
  connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'`),
  `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`.
  The CSP allows the report's inline CSS and blocks scripts and external assets.
- **Error envelope** for every non-2xx JSON response:
  `{"error": {"code": "...", "message": "...", "details": {...}|null}}` — including malformed
  JSON (`422 VALIDATION_ERROR`), unknown `/api/*` paths (`404 NOT_FOUND` JSON, never SPA HTML),
  auth failures, ownership 404s, rate limits and unhandled exceptions (generic 500 envelope).
- **SPA fallback**: non-API GET paths serve files from `FRONTEND_DIST_DIR` when they exist,
  otherwise `index.html`; path traversal is rejected and `/api` / `/api/*` never falls back to
  HTML.
- **Lifespan**: `mark_stale_scans_failed()` (scans left `queued`/`running` by a restart become
  `failed` with a `SERVER_RESTARTED` diagnostic), then `start_worker()`; shutdown calls
  `stop_worker()` and waits briefly for the thread.

### 2.3 Auth, sessions and ownership

- Passwords are hashed with a slow salted KDF (W2 `auth_service`); login/registration issue an
  HS256 JWT (`sub` = user id, `iat`, `exp` from `SESSION_TTL_HOURS`) stored in the `cg_session`
  cookie: `HttpOnly`, `SameSite=Lax`, `Path=/`, `Secure` when `COOKIE_SECURE=true` (required in
  production). JSON responses contain the user object only, never a token.
- `get_current_user` validates the cookie for protected routes; `get_owned_scan` loads a scan
  filtered by `user_id` and returns `404 NOT_FOUND` for missing or foreign scans, so every
  scan-scoped route (detail, files, delete, findings, functions, graph, report) has the same
  ownership boundary and does not leak existence.
- In-process rate limiting guards auth endpoints and `POST /scans` (`429 RATE_LIMITED`,
  configurable/disable-able via `RATE_LIMIT_ENABLED` for tests).

### 2.4 Database (`backend/app/models.py`, `backend/alembic/versions/0001_initial.py`)

PostgreSQL 16 via SQLAlchemy 2 + psycopg 3. Five tables:

- `users` — id (UUID), email (unique), display_name, password_hash, timestamps.
- `scans` — id, user_id, status, stage, progress, source_kind, engine_version, model_version,
  graph_mode, summary (JSONB), error_message, timestamps.
- `findings` — id, scan_id, source (`bandit`/`semgrep`), rule_id, title, message, severity,
  confidence, cwe, file_name, start_line, end_line, evidence, explanation, remediation, metadata.
- `functions` — id, scan_id, file_name, function_name, start_line, end_line, status
  (`scored`/`skipped`/`failed`), risk_score, risk_band, attention_summary, diagnostics.
- `function_graphs` — id, function_id (unique), graph (JSONB: nodes/edges), builder_version.

`alembic upgrade head` is idempotent and runs once per container start in
`docker/entrypoint.sh` after a bounded DB wait.

### 2.5 Scan intake and worker (`backend/app/services/scan_*`, `backend/app/worker/`)

- **Validation** (`scan_validation.py`): multipart `mode=paste|files`. Paste = one filename +
  content. Files = 1–20 parts, total decoded text ≤ 1,048,576 bytes, base-name-only filenames,
  duplicate rejection, allowed extensions mapped to `python|javascript|typescript|c|cpp`,
  NUL/binary rejection, mixed unsupported files skipped with `UNSUPPORTED_FILE`/`BINARY_FILE`
  diagnostics while valid files proceed, all-skipped → `422`. `mode=zip` → `422 ZIP_UNSUPPORTED`.
- **Queue** (`worker/worker.py`): module-level `queue.Queue[str]`, one daemon thread named
  `codeguardian-scan-worker`, idempotent `start_worker`/`stop_worker`, `enqueue_scan`,
  `worker_status` (used by `/health`), `mark_stale_scans_failed`.
- **Pipeline** (`worker/tasks.py::process_scan`): stages `detecting → sast → cag → scoring →
  summarizing → done` with persisted checkpoints, isolated stage failures and defensive
  finalization; temp workdirs are always cleaned up.

### 2.6 SAST (`backend/app/analysis/sast/`)

- `runner.py` executes a fixed argv with `shell=False`, `cwd` = per-scan temp dir, an
  allow-listed environment, `TOOL_TIMEOUT_SECONDS` timeout and bounded output. On Windows it
  shortens paths for tools; it never interpolates user text into a command line.
- **Bandit adapter:** runs on staged Python files with JSON output; maps severity/confidence,
  CWE from `issue_cwe.id`, line range and code evidence.
- **Semgrep adapter:** runs `semgrep --config <SEMGREP_RULES_DIR> --json --metrics=off
  --disable-version-check <staged files>`; no registry, no remote config, no metrics upload.
  Rules are the 18 YAML files under `backend/rules/semgrep/{javascript,typescript,c_cpp}/`.
- **Explanations:** `backend/rules/explanations/index.json` supplies deterministic
  explanation/remediation text per rule id (and Bandit test ids); missing entries get a safe
  generic explanation.
- Every finding has non-empty `title`, `message`, `explanation`, `remediation`; the stored count
  is capped at `MAX_FINDINGS` with `findings_capped: true`.

### 2.7 CAG builder (`backend/app/analysis/cag/`)

- Parses C/C++ with tree-sitter-cpp and emits a per-function graph: 12 node kinds (`entry`,
  `exit`, `declaration`, `assignment`, `call`, `if`, `loop`, `switch`, `return`, `jump`,
  `block-other`, `expression-other`) and 6 directed edge families (`ast`, `cfg`, `control`,
  `data`, `dom`, `postdom`). Builder version `1.0.0`.
- `full` mode is the default; `lite` is an explicitly labelled fallback for functions whose
  control structure cannot be represented fully (e.g. size pressure). Unsupported constructs
  (`goto`, some declarations/expressions) cause the function to be recorded as `skipped` with a
  structured diagnostic such as `UNSUPPORTED_CONSTRUCT`; nothing is invented.
- At most `MAX_CAG_FUNCTIONS` (30) functions are analysed per scan; the summary records counts.

### 2.8 ML scorer (`backend/app/analysis/ml/`)

- `artifact.py` verifies `manifest.json` SHA-256 hashes for `model.pt`, `vocab.json`,
  `config.json`, `thresholds.json`, loads the weights with `torch.load(weights_only=True)` on
  CPU in `eval()` mode, and reports `artifact_status` for `/health` and `/meta/model-card`.
  Missing, corrupt or tampered artifacts raise `ModelUnavailable`; functions are then stored as
  `skipped` with `MODEL_UNAVAILABLE` rather than receiving fake scores.
- `predict.py` (`TorchScorer.score_graphs`) runs batched inference under `inference_mode()`,
  applies the validation-fitted temperature from `config.json` (`p = sigmoid(logit / T)`,
  `T = 3.894711`), preserves input order, returns a probability, a risk band from artifact
  thresholds (`low < 0.46 ≤ medium < 0.47 ≤ high`) and attention normalized to sum to 1 per
  graph.
- `model.py` is the shared `CagGnn` definition (token/kind embeddings, two relation-aware GIN
  layers with `index_add_`, attention pooling, classifier). 242,114 parameters; no network.
- **Model quality caveat:** test ROC-AUC 0.5311 (95% CI 0.4910–0.5678), accuracy 0.5078 below
  the 0.5589 majority baseline and 0.5211 bag-of-tokens logistic baseline; test bands low 341 /
  medium 77 / high 482. See `docs/evaluation-report.md` and `docs/model-card.md`.

### 2.9 Reports, analytics, methodology (`backend/app/reports/`, `services/`)

- `report_service` builds a versioned (`report_version: "1.0"`) report from stored rows:
  scan metadata, summary, findings, functions, diagnostics, methodology statement and model card
  summary. `format=json` is an attachment download; `format=html` is a self-contained printable
  document: inline `<style>`, no `<script>`, no external URLs, every untrusted value
  HTML-escaped, CSP-compatible. Only a successful `GET`/`HEAD` HTML report response relaxes
  framing to same-origin (`frame-ancestors 'self'`, `X-Frame-Options: SAMEORIGIN`) so the
  Report tab can load it into its hidden print iframe; every other response (including JSON
  reports, 401/404 errors and the SPA) keeps `frame-ancestors 'none'` and `X-Frame-Options:
  DENY` (`backend/app/core/security.py`, `backend/app/main.py`).
- `analytics_service` computes the user-scoped summary (counts, findings by severity/source/
  language, top CWEs, functions by band, recent scans).
- `meta_service` serves the committed model card (`ml/artifacts/cag-gnn-v1/model-card.json`),
  graph mode, and rules summary (Bandit enabled, 18 Semgrep rules); when the artifact is absent
  it returns `available: false` and the UI shows an honest unavailable state.
- `health_service` probes database (`SELECT 1`), worker thread/queue, model artifact, Semgrep and
  Bandit (versions cached in-process). Status is `ok` only when every check is ok, otherwise
  `degraded`, always HTTP 200 with the per-check object.

### 2.10 Deployment assets (`docker/`, `docker-compose.yml`, `.github/workflows/ci.yml`)

- Multi-stage Dockerfile: Node 20 builds the SPA; Python 3.12-slim runtime installs CPU-only
  PyTorch first, then the backend and `requirements-tools.txt`; copies built SPA and the
  committed artifact; runs as non-root `appuser`; entrypoint waits for DB, runs
  `alembic upgrade head`, then `exec`s one Uvicorn process on `$PORT` (7860).
- `docker-compose.yml` runs `postgres:16` with a named volume/healthcheck plus the app.
- `.github/workflows/ci.yml` uses only free GitHub-hosted runners: backend pytest with a
  `postgres:16` service, frontend build + tests, browser E2E (Playwright against uvicorn +
  `postgres:16` + built SPA, added 2026-12-31; the E2E job sets `RATE_LIMIT_ENABLED=false`
  because the suite registers a fresh user per spec from one loopback IP, while rate limiting
  remains covered by backend tests), and a Docker build (no push/secrets).
- `scripts/smoke_public.py` is a stdlib-only smoke client for any base URL.

## 3. Data flow and scan sequence

```
User → SPA (New scan) → POST /api/v1/scans (multipart)
  → auth + rate limit + validation → row scans(status=queued, stage=queued) → 202 {id}
  → enqueue_scan(id) → worker thread picks it up
      detecting: stage=detecting → resolve staged files, build workdir
      sast:      stage=sast      → run_sast(files) → Bandit/Semgrep findings + diagnostics
      cag:       stage=cag       → analyze_cpp_files(C/C++ files) → graphs + skipped diagnostics
      scoring:   stage=scoring   → load_scorer() → TorchScorer.score_graphs → bands + attention
      summarizing: stage=summarizing → summary JSON, caps, counts, graph_mode, diagnostics
      terminal:  completed | partial (diagnostics present) | failed (error_message, diagnostics)
  → SPA polls GET /api/v1/scans/{id} every 2 s while queued/running; stops on terminal
  → terminal transition invalidates findings, functions, graph, report, analytics queries
  → Findings tab: GET /scans/{id}/findings + /scans/{id}/files (code viewer highlight)
  → Functions/Graph: GET /scans/{id}/functions + /scans/{id}/functions/{fid}/graph
  → Report tab: GET /scans/{id}/report?format=json|html
  → Dashboard/Methodology: GET /analytics/summary, GET /meta/model-card, GET /health
```

Request lifecycle for a protected API call: security-header middleware → router → auth
dependency (cookie JWT) → ownership dependency (scan filtered by user) → service → Pydantic
response model → JSON with error envelope on any failure.

## 4. Ownership map

| Area | Owner | Main paths |
|---|---|---|
| Foundation, contracts, models, schemas, fixtures | W0 | `docs/contracts/`, `backend/app/models.py`, `backend/app/schemas/`, `backend/alembic/`, `frontend/src/lib/api/types.ts`, `fixtures/` |
| Infra, Docker, health, deploy runbook | W1 | `docker/`, `docker-compose.yml`, `.dockerignore`, `backend/app/services/health_service.py`, `backend/app/api/v1/health.py`, `docs/deploy-free.md` |
| Core backend, auth, errors, app factory | W2 | `backend/app/main.py`, `backend/app/core/`, `backend/app/api/deps.py`, `backend/app/api/v1/auth.py`, `backend/app/services/auth_service.py`, `ownership.py` |
| SAST adapters, rules, explanations | W4 | `backend/app/analysis/sast/`, `backend/rules/`, `docs/sast-rules.md` |
| CAG builder | W5 | `backend/app/analysis/cag/`, `docs/cag-design.md` |
| ML dataset, training, artifact, inference | W6 | `ml/`, `backend/app/analysis/ml/`, `docs/evaluation-report.md`, `docs/model-card.md` |
| Scan pipeline, worker, scan/results services | W3 | `backend/app/services/scan_*`, `summary_service.py`, `findings_service.py`, `functions_service.py`, `backend/app/worker/`, `backend/app/api/v1/{scans,findings,functions}.py` |
| Reports, analytics, meta | W7 | `backend/app/reports/`, `backend/app/services/{report,analytics,meta}_service.py`, `backend/app/api/v1/{reports,analytics,meta}.py` |
| Frontend shell, auth UI, API client, design system | W8 | `frontend/src/app/`, `frontend/src/components/`, `frontend/src/features/{auth,landing}/`, `frontend/src/lib/` |
| Dashboard, scan intake, workspace, findings UI | W9 | `frontend/src/features/{dashboard,scan-intake,workspace,findings,functions}/` |
| Graph Explorer UI | W10 | `frontend/src/features/graph/` |
| Report tab and methodology UI | W11 | `frontend/src/features/report/`, `frontend/src/features/methodology/` |
| Integration, E2E, CI, release docs | W12 | `e2e/`, `scripts/`, `.github/workflows/ci.yml`, `README.md`, `docs/architecture.md`, `docs/demo-script.md`, `docs/handoffs/W12.md`; integration edits recorded in `DECISIONS.md` and the W12 handoff |

## 5. Decision log

| # | Decision | Why | Consequence / limitation |
|---|---|---|---|
| A-1 | **In-process worker** (`queue.Queue` + one daemon thread) instead of Redis/Celery | Zero budget and single-container constraint; a second service or broker is out of scope | One scan at a time per process; queue is not durable. Startup marks stale `queued`/`running` scans `failed` (`SERVER_RESTARTED`); one Uvicorn process only |
| A-2 | **Single container** with SPA served by FastAPI | Free hosting limits and simpler CORS/cookie model; same-origin CSP | No CDN; static assets served by the API process; build is code-split to keep chunks reasonable |
| A-3 | **Zero-budget tools only**: Bandit, Semgrep OSS local rules, PyTorch CPU, PostgreSQL, free CI runners | No paid APIs or LLM calls; deterministic and reproducible | Curated 18 Semgrep rules (subset, not full taint analysis); no pretrained code model |
| A-4 | **No code execution**; submitted code is staged as text in a temp dir | Security and ethics of a student prototype; static analysis only | No compile/run feedback; Semgrep/Bandit parse text only; NUL/binary rejected |
| A-5 | **CAG full mode with labelled `lite` fallback**, unsupported functions skipped | Statement-level graph needs representable control structure; faking graphs would be dishonest | `goto`/some constructs are skipped with `UNSUPPORTED_CONSTRUCT`; pointer/field/array data flow omitted |
| A-6 | **Honest model caveat everywhere** (model card, report statement, landing, report tab, README) | Test metrics are near random (ROC-AUC 0.5311, accuracy 0.5078 < 0.5589 majority; bag-of-tokens baseline 0.5211) | Scores are shown as a demonstration signal; high bands read `High (demo)`, null bands/skipped functions show `Insufficient evidence`/`Not scored` |
| A-7 | **Artifact manifest hash verification** at load | Detect missing/corrupt/tampered artifacts without network | Tampered artifact → `MODEL_UNAVAILABLE`/skipped functions, never silent bad scores; `metrics.json`/`model-card.json` not self-hashed |
| A-8 | **Deterministic explanations and reports**, no LLM | Reproducible, free, testable, no hallucinated advice | Explanation text is rule-level, not context-aware; HTML report is print-to-PDF only (no server-side PDF) |
| A-9 | **HTML report is self-contained** with inline CSS, no scripts, no external URLs, escaped text | Printable offline artifact that works under CSP | PDF quality depends on the browser print dialog; cross-browser print not pixel-verified |
| A-10 | **Cookie session** (HttpOnly, SameSite=Lax, Secure in production), no tokens in JSON/localStorage | Smaller XSS blast radius, same-origin SPA | CSRF mitigated by SameSite=Lax and same-origin JSON/multipart routes; no OAuth/refresh tokens (deferred) |
| A-11 | **SPA code splitting via `manualChunks`**, route lazy loading reverted | Removes >500 kB warning without breaking the polling fake-timer test | All routes load in the initial app chunk; vendor/editor/graph chunks are cached separately |
| A-12 | **Free deployment runbook** with HF Docker Spaces caveat + local Compose/Cloudflare Quick Tunnel backup | HF Docker Spaces on personal free accounts were paid as of 2026-12-28; never pay | Public URL requires user accounts (not deployed); CI passed and local Compose was verified on 2026-12-30 |
| A-13 | **W12 CCR dispositions** in `docs/contracts/DECISIONS.md` (W2 405 code, test-only `TEST_DATABASE_URL`, W4 empty `run_sast`, W5 builder version, W7 smoke cleanup, deferred W9 items) | Keeps frozen contracts stable; smoke tests updated by coordinator commits | Frozen-path diff vs `foundation-v0` is empty; no schema/TS/migration changes |
| A-14 | **Playwright E2E as a standalone project** (`e2e/`) | Keeps browser deps out of the frontend manifest; runs against any base URL | Requires a running stack with real Semgrep/Bandit/artifact; Chromium headless run only; not part of `npm test`; `@axe-core/playwright` lives only in `e2e/` |
| A-15 | **Same-origin framing exception for the printable HTML report only** (`frame-ancestors 'self'` + `X-Frame-Options: SAMEORIGIN` on successful `GET`/`HEAD /api/v1/scans/<id>/report?format=html`) | The Report tab prints via a hidden same-origin iframe; strict `frame-ancestors 'none'` blocked that iframe | Every other response, including JSON reports and 401/404 errors, keeps `frame-ancestors 'none'`/`DENY`; cross-origin framing stays blocked |

## 6. Verification map

- Backend unit/integration/contract tests: `backend/tests/` (535 tests at W12; 564 after the
  P0-1 recalibration on 2026-12-30; 565 after adding the report-framing test on 2026-12-31).
- Frontend unit/component tests: `frontend/src/**/*.test.tsx` (22 files, 214 tests after P0-1)
  and `npm run build`.
- Browser journeys: `e2e/specs/*.spec.ts` (7 specs / 10 tests, headless Chromium: auth, paste
  scan, files scan, ownership/delete, Cytoscape canvas pixels, report print + PDF, 390×844
  mobile viewport, axe-core WCAG 2.0/2.1 A+AA) — see `docs/handoffs/W12.md` for the exact run.
- Smoke client: `scripts/smoke_public.py`.
- Static Docker asset checks: `backend/tests/infra/test_docker_assets.py`.
- Model artifact tests: `backend/tests/ml/` (manifest hashes, model card schema, inference
  invariants).
