# CodeGuardian AI

Zero-budget Computer Science Engineering graduation prototype: a web platform that reviews
source code with static analysis (Bandit + Semgrep OSS) and a CAG-inspired statement-level
graph neural network over C/C++ functions, then explains every result, stores scan history,
shows analytics and exports JSON / printable HTML reports.

> **Status: `prototype-v0.2` (post-release hardening; the initial integration release was `prototype-v0.1`).** Everything a user touches is real:
> authentication, scan intake, the in-process worker, Bandit/Semgrep, the CAG builder, the
> trained PyTorch GNN artifact, results APIs, the React workspace, JSON/HTML reports, analytics
> and the methodology page. No paid service, LLM, code execution or invented metric is used.
>
> **Honest headline:** static analysis findings are real deterministic rule matches. The CAG-GNN
> risk score is a **demonstration signal, not a working vulnerability detector** — on its held-out
> test split it is near random (ROC-AUC 0.5311, 95% CI 0.4910–0.5678; accuracy 0.5078, below
> the 0.5589 majority-class baseline). The UI, reports and model card say so everywhere the score
> appears.

## Three layers

1. **Static analysis (SAST).** Python is scanned by Bandit; JavaScript/TypeScript and C/C++ by
   Semgrep OSS with 18 original local rules (9 JS/TS, 9 C/C++), each with CWE metadata and a
   deterministic explanation/remediation entry. No registry rules and no network access at scan
   time (`--metrics=off --disable-version-check`).
2. **CAG-inspired GNN (C/C++ only).** For each parsed C/C++ function the backend builds a
   statement-level Control-Attention Graph (12 node kinds, 6 directed edge families: `ast`, `cfg`,
   `control`, `data`, `dom`, `postdom`) and scores it with `cag-gnn-v1` (pure-PyTorch
   relation-aware GIN, 242,114 parameters, CPU), returning a risk band and normalized per-node
   attention weights. Unsupported constructs are skipped honestly (`UNSUPPORTED_CONSTRUCT`), and
   functions that cannot be scored are shown as skipped, never faked.
3. **Deterministic results and reports.** Findings, functions, graphs, summaries, analytics,
   JSON reports and self-contained printable HTML reports are produced from stored data with no
   generative model.

## Architecture

```
 Browser (React 18 + TypeScript + Vite SPA, served by FastAPI from frontend/dist)
   │  same-origin /api/v1 requests, HttpOnly session cookie
   ▼
 FastAPI app (backend/app/main.py) ── security headers, request id, error envelope, rate limits
   ├─ /api/v1/auth          register / login / logout / me
   ├─ /api/v1/health        database, worker, model, Semgrep, Bandit probes
   ├─ /api/v1/scans         multipart paste/files intake, list, detail, files, delete
   ├─ /api/v1/scans/{id}/findings|functions|graph|report
   ├─ /api/v1/analytics/summary
   └─ /api/v1/meta/model-card
   │
   ├─ PostgreSQL 16 (SQLAlchemy 2 + Alembic 0001_initial; users, scans, findings,
   │                  functions, function_graphs)
   └─ In-process worker (queue.Queue + one daemon thread, started in app lifespan)
        └─ process_scan: detecting → sast → cag → scoring → summarizing → done/partial/failed
             ├─ run_sast()          → Bandit + Semgrep adapters (fixed argv, shell=False, timeout,
             │                        allow-listed env, temp workdir)
             ├─ analyze_cpp_files() → tree-sitter-cpp → statement-level CAG (full, or lite fallback)
             ├─ load_scorer()       → manifest hash check → cag-gnn-v1 inference (CPU, no network)
             └─ persist findings/functions/graphs/summary → results APIs → UI / report / analytics
```

More detail: [`docs/architecture.md`](docs/architecture.md). Decision record:
[`docs/contracts/DECISIONS.md`](docs/contracts/DECISIONS.md). Design background:
[`docs/cag-design.md`](docs/cag-design.md), [`docs/product-plan.md`](docs/product-plan.md).

## Features

- **Accounts and ownership.** Email + password registration/login, HS256 JWT in an `HttpOnly`,
  `SameSite=Lax` cookie (`Secure` in production), no tokens in JSON bodies or `localStorage`.
  Every scan-scoped endpoint returns `404 NOT_FOUND` to another user.
- **Scan intake.** Paste one file or upload up to 20 files (≤ 1,048,576 bytes total) with
  supported extensions: `.py`, `.js/.jsx`, `.ts/.tsx`, `.c/.h`, `.cpp/.cc/.cxx/.hpp`. Base-name
  only, duplicate/binary/oversized/unsupported inputs are rejected or skipped with diagnostics.
  ZIP upload is not supported (`ZIP_UNSUPPORTED`). Submitted code is analyzed as text only and is
  never executed or compiled.
- **Truthful scan status.** `completed`, `partial` (with diagnostics) or `failed`; pipeline stage
  and progress are persisted; scans left `queued`/`running` by a server restart are marked failed
  with a `SERVER_RESTARTED` diagnostic.
- **Workspace.** Overview (summary, severities, sources, languages, top CWEs, risk bands, files,
  diagnostics), Findings (filters, pagination, detail with explanation/remediation/evidence and a
  read-only CodeMirror viewer that highlights the finding lines), Functions (status, risk band,
  attention summary), Graph Explorer (Cytoscape canvas + keyboard-accessible table fallback,
  edge-type toggles, node inspector, attention focus, `?function=` deep link), Report tab.
- **Reports.** JSON download and self-contained printable HTML (inline CSS, no scripts, no
  external assets, all untrusted text escaped); browser Print → Save as PDF, no server-side PDF.
- **Analytics and methodology.** User-scoped dashboard summary; `/methodology` shows the live
  model card (`GET /api/v1/meta/model-card`), the 18 Semgrep rules and Bandit summary, with an
  honest unavailable state if the artifact is missing.
- **Free CI and E2E.** GitHub-hosted CI workflow (`.github/workflows/ci.yml`) and a standalone
  Playwright suite (`e2e/`).

## Supported languages and limits

| Language | SAST | CAG-GNN risk score |
|---|---|---|
| Python | Bandit 1.9.4 + deterministic explanations | — |
| JavaScript / TypeScript | Semgrep 1.190.0, 9 local rules | — |
| C / C++ | Semgrep 1.190.0, 9 local rules | Statement-level CAG + `cag-gnn-v1` (supported C subset) |

- Per scan: ≤ 20 files, ≤ 1 MB total text, ≤ 200 stored findings, ≤ 30 CAG functions (oldest/extra
  items are capped and flagged in the summary, never silently dropped).
- CAG covers a supported C subset; pointer/field/array data flow is conservatively omitted,
  `goto` and some constructs are unsupported (function is `skipped` with a diagnostic). `full`
  mode is used when possible, with a labelled `lite` fallback.
- The GNN was trained only on C/C++ functions that build a full CAG; see the model caveat above.
- No GitHub OAuth/repo import, no ZIP upload, no LLM explanations, no server-side PDF, no
  multi-worker queue. Full deferred list in
  [`docs/workstreams.md`](docs/workstreams.md) §5.6.

## Quick start with Docker Compose

Requires Docker Desktop (or any Docker Engine with Compose v2). Verified locally on 2026-12-30
with Docker Desktop 4.103.0 (Engine 29.10.2, Compose v5.8.1): image build, `docker compose up --build`,
health, smoke (11/11 checks), Playwright E2E (5/5) and `docker compose restart app` all passed.
The image is ~2.19 GB (CPU-only PyTorch, Semgrep, Bandit and the built SPA) and runs as non-root
`appuser`; `/app/backend`, `/app/frontend/dist` and `/app/ml` are read-only to it.

```bash
# Optional for a local demo; use a strong secret for anything public.
# PowerShell: $env:JWT_SECRET = "<32+ random chars>"
export JWT_SECRET="<32+ random chars>"
docker compose up --build
# wait for "Application startup complete", then:
curl -fsS http://localhost:7860/api/v1/health
```

Open <http://localhost:7860>. The app container waits for Postgres, runs `alembic upgrade head`
once, then starts one Uvicorn process on port 7860 as `appuser`. PostgreSQL is published only on
`127.0.0.1:5433` by default (override with `POSTGRES_PORT`) so it does not collide with a local
PostgreSQL on 5432. Restarting is idempotent (`docker compose restart app`) and keeps the named
volume; `docker compose down -v` resets the database volume. The Compose file and Dockerfile are
also statically checked by `backend/tests/infra/test_docker_assets.py`.

## Local setup without Docker

Prerequisites: Python 3.12, Node.js ≥ 20, PostgreSQL 16 reachable locally.

```powershell
# 1. Database (example with a local Postgres 16)
#    create role codeguardian password 'codeguardian'; create database codeguardian owner codeguardian;

# 2. Backend
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
# CPU-only torch is enough: pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements-tools.txt        # Bandit + Semgrep
$env:DATABASE_URL = "postgresql+psycopg://codeguardian:codeguardian@localhost:5432/codeguardian"
alembic upgrade head

# 3. Frontend production build (served by FastAPI)
cd ..\frontend
npm ci
npm run build

# 4. Run one Uvicorn process from backend/ (env defaults match local paths)
cd ..\backend
uvicorn app.main:app --host 127.0.0.1 --port 7860
```

Open <http://127.0.0.1:7860>. For frontend hot-reload development run `npm run dev` in
`frontend/` (Vite proxies `/api` to `VITE_API_PROXY_TARGET`, default `http://localhost:8000`).

On Linux/macOS use `source .venv/bin/activate` and the same commands. Without Docker the
`/api/v1/health` probes report each dependency truthfully; a missing Semgrep/Bandit binary or
model artifact shows `ok: false` for that check rather than a fake success.

### Smoke test any running instance

`scripts/smoke_public.py` uses only the Python standard library and walks the full journey
(health → unknown API 404 → register → paste scan → poll → findings → functions → graph → JSON
report → HTML report → analytics → model card, plus an optional files-mode C/C++ scan):

```powershell
backend\.venv\Scripts\python.exe scripts\smoke_public.py `
  --base-url http://127.0.0.1:7860 --fixture-dir fixtures\sample-project
```

Exit code 0 only when every check passes; it prints a JSON report with the health object,
timings, scan summary and IDs. It creates one throwaway account per run.

## Environment variables

Copy `.env.example` to `.env` for local use; never commit `.env`. Names are frozen in
`docs/workstreams.md` §2.6.

| Variable | Default (`.env.example`) | Purpose |
|---|---|---|
| `ENV` | `development` | `development` / `test` / `production`; production requires `COOKIE_SECURE=true` and a strong `JWT_SECRET` |
| `DATABASE_URL` | `postgresql+psycopg://codeguardian:codeguardian@localhost:5432/codeguardian` | SQLAlchemy URL; Neon needs `?sslmode=require` |
| `JWT_SECRET` | `dev-change-me` | HS256 signing key; set a random 32+ character value in production |
| `COOKIE_SECURE` | `false` | `true` in production (HTTPS-only cookie) |
| `SESSION_TTL_HOURS` | `168` | Session cookie lifetime |
| `RATE_LIMIT_ENABLED` | `true` | In-process rate limits on auth and `POST /scans` |
| `LOG_LEVEL` | `INFO` | Structured log level |
| `FRONTEND_DIST_DIR` | `../frontend/dist` | Built SPA directory served by FastAPI (`/app/frontend/dist` in Docker) |
| `MODEL_ARTIFACT_DIR` | `../ml/artifacts/cag-gnn-v1` | Model artifact directory (`/app/ml/artifacts/cag-gnn-v1` in Docker) |
| `SEMGREP_RULES_DIR` | `./rules/semgrep` | Local Semgrep rule directory |
| `EXPLANATIONS_DIR` | `./rules/explanations` | Deterministic explanation index |
| `SEMGREP_BIN` | `semgrep` | Semgrep executable (resolved beside the venv Python if not on `PATH`) |
| `MAX_TOTAL_BYTES` | `1048576` | Upload total text limit |
| `MAX_FILES` | `20` | Upload file-count limit |
| `MAX_FINDINGS` | `200` | Stored findings cap per scan |
| `MAX_CAG_FUNCTIONS` | `30` | CAG functions analysed per scan |
| `TOOL_TIMEOUT_SECONDS` | `45` | Per-tool subprocess timeout |
| `ENGINE_VERSION` | `0.1.0` | Engine version recorded on scans |
| `DEMO_USER_EMAIL` / `DEMO_USER_PASSWORD` | empty | Only for optional `backend/scripts/seed_demo.py` |
| `TEST_DATABASE_URL` | unset | **Test-only** setting (CCR-W2-2) used by the backend test suite; not runtime config |
| `VITE_API_PROXY_TARGET` | `http://localhost:8000` | Frontend dev-server proxy target (optional) |

## Tests, build and E2E

All commands below were run in the W12 environment except where noted; exact counts and
evidence are in [`docs/handoffs/W12.md`](docs/handoffs/W12.md).

```powershell
# Backend (565 tests; needs PostgreSQL and Bandit/Semgrep installed)
cd backend
$env:TEST_DATABASE_URL = "postgresql+psycopg://codeguardian:codeguardian@localhost:5432/codeguardian_test"
.\.venv\Scripts\python.exe -m pytest -q

# Frontend (22 files / 214 tests + production build)
cd ..\frontend
npm ci
npm test -- --run
npm run build
```

### Playwright E2E

`e2e/` is a standalone Playwright project (its own `package.json` / lockfile) that drives a
running stack with a real browser. Its 7 spec files (10 tests, headless Chromium) cover:

- **Journeys:** register → empty dashboard → sign out → wrong password → sign in; paste Python
  scan with findings/detail/XSS escaping, JSON download and self-contained HTML checks; files
  scan of `fixtures/sample-project` with functions, graph table and inspector, report and
  methodology model card; ownership isolation (second user gets 404) and delete cancel/confirm;
  anonymous `/app` redirect.
- **Cytoscape canvas pixels (`graph-canvas.spec.ts`):** probes the real layered canvases drawn
  by Cytoscape (painted layers, opaque pixel count, distinct colours, painted bounding box and
  per-layer hashes), then selects the top-attention node and asserts the canvas signature
  changes — proof the graph is rasterised and repaints on selection, without screenshot
  baselines.
- **Printable report and browser PDF (`report-print.spec.ts`):** stubs `window.print` before
  the report iframe loads, asserts `Print / Save as PDF` loads the same-origin printable iframe
  and calls print once per click (reusing the iframe on the second click), then opens
  `/api/v1/scans/<id>/report?format=html` and renders it with headless Chromium `page.pdf()`
  (A4, print backgrounds), asserting `%PDF-`, >10 KB and at least two page objects. The native
  browser print dialog itself is not automated.
- **Mobile viewport (`mobile.spec.ts`):** 390×844 touch viewport across `/`, `/methodology`,
  `/login`, `/register`, dashboard, paste scan (C source with functions), workspace tabs
  Overview/Findings/Functions/Report, report actions and methodology; asserts no horizontal
  overflow, ≥23.5 px touch targets inside the viewport, the skip link focuses `#main` via
  Tab/Enter, and report actions stay on screen. This is Chromium touch emulation, not a real
  device pass.
- **Accessibility (`accessibility.spec.ts`):** `@axe-core/playwright` (axe-core 4.14.1, MPL-2.0)
  scans public pages, dashboard, intake (paste + upload), workspace tabs, finding detail,
  graph table view and graph explorer with the `wcag2a`, `wcag2aa`, `wcag21a`, `wcag21aa` tags
  under reduced motion and asserts zero violations. Automated axe checks are not a full WCAG
  audit or manual screen-reader pass.

The E2E stack should set `RATE_LIMIT_ENABLED=false` (as the CI `e2e` job does): the suite
registers a fresh user per spec from one loopback IP and the per-IP register limiter
(20 hits / 300 s) would otherwise return `429 RATE_LIMITED` on repeated local runs. Rate
limiting stays covered by backend tests. `@axe-core/playwright` is a devDependency of `e2e/`
only, not of the frontend app.

```powershell
cd e2e
npm ci
npx playwright install chromium

# Against any running instance (local uvicorn or a public URL):
$env:E2E_BASE_URL = "http://127.0.0.1:7860"
npx playwright test

# Or let Playwright start the server itself (env for the child process must already be set):
$env:E2E_WEB_SERVER_COMMAND = "uvicorn app.main:app --host 127.0.0.1 --port 7860"
npx playwright test
```

The suite uses `workers: 1`, `retries: 0`, unique accounts per test, and keeps traces/screenshots
only on failure. It expects the real model artifact and real Semgrep/Bandit to be installed; it
does not mock the backend.

### CI

`.github/workflows/ci.yml` runs on GitHub-hosted free runners (no secrets, no paid runners):

- **backend**: Python 3.12 + `postgres:16` service, CPU PyTorch, `requirements-tools.txt`,
  `alembic upgrade head`, full `pytest -q` against a dedicated test database.
- **frontend**: Node 20, `npm ci`, `npm run build`, `npm test -- --run`.
- **e2e** (added 2026-12-31): builds the SPA, applies migrations to a `postgres:16` service,
  starts uvicorn serving the built SPA with real Semgrep/Bandit/model artifact
  (`RATE_LIMIT_ENABLED=false` for the test stack only), installs Chromium and runs all 10
  `e2e/` Playwright tests (journeys, canvas pixels, report/PDF, mobile viewport, axe); traces,
  screenshots and Playwright report upload on failure.
- **docker**: `docker build -f docker/Dockerfile .` only (no push, no registry login).

The workflow ran on GitHub Actions for `main`: run `52700306836` at `c123fae` (Docker hardening)
and earlier `52677930304` at `c41a152` / `52677242476` at `ba7e882` passed all three original
jobs, including the Docker image build; runs `52738303373` at `e43c313` and `52767461004` at
`627a7e6` also passed, and run `52891943962` at `a7666c7` passed all four jobs including the new
browser E2E job. A temporary public demo was verified on 2026-12-30 with local
Docker Compose + a Cloudflare Quick Tunnel (ephemeral URL); see the deployment notes below.

## Dataset, model and artifact provenance

- **Dataset:** Devign / CodeXGLUE defect-detection (C/C++ functions from FFmpeg and QEMU,
  binary function-level security-defect labels). Raw `function.json` is 61,532,917 bytes, 27,318
  records, SHA-256 `0a3b2d561dc6280e53795886ede727d0045c016d083905ba3e9ce384a7eab246`, downloaded
  2026-12-28 from the URL in [`docs/evaluation-report.md`](docs/evaluation-report.md). Raw and
  processed datasets are **not** committed (`.gitignore`: `ml/data/raw`, `ml/data/processed`);
  scripts, manifests and split hashes are in `ml/`.
- **Preprocessing:** 27,318 raw → 27,213 deduped → 6,000 eligible (4,200 train / 900 validation /
  900 test, grouped by `(project, commit_id)`, seed 42; zero leakage overlap). 11,564 skipped by
  the cap, 5,745 `PARSE_FAILED`, 3,878 `UNSUPPORTED_CONSTRUCT`, 26 `NODE_LIMIT`.
- **Model (`cag-gnn-v1`):** pure-PyTorch relation-aware GIN (token/kind embeddings, two
  relation-aware layers, attention pooling), 242,114 parameters, CPU, seed 42, early-stopped at
  epoch 12. Scalar temperature scaling fitted on validation (`T = 3.894711`,
  `p = sigmoid(logit / T)`) is stored in `config.json` and applied at inference. Validation-selected
  thresholds `low_max = 0.46`, `high_min = 0.47` (low < 0.46, medium 0.46–<0.47, high ≥ 0.47):
  `high_min` maximises balanced accuracy `(TPR + TNR) / 2` on the validation grid, `low_max`
  maximises negative-class F1 strictly below `high_min`.
- **Held-out test metrics (900 functions, evaluated once):** accuracy **0.5078** (95% bootstrap
  CI 0.4744–0.5389), precision 0.4523, recall 0.5491, F1 0.4960 (95% CI 0.4529–0.5343), ROC-AUC
  **0.5311** (95% CI 0.4910–0.5678), PR-AUC 0.4707 (95% CI 0.4261–0.5257), Brier 0.2471,
  confusion matrix TN 239 / FP 264 / FN 179 / TP 218; test bands low 341 / medium 77 / high 482.
  Baselines: majority accuracy **0.5589**; bag-of-tokens logistic (validation threshold 0.40)
  accuracy 0.5211, F1 0.5029, ROC-AUC 0.5218, PR-AUC 0.4646; AST-only ablation accuracy 0.4800,
  F1 0.4633, ROC-AUC 0.4901. Per-project test ROC-AUC: FFmpeg 0.4725 (317 functions), qemu 0.5468
  (583 functions). This is near-random performance and is disclosed in the model card, reports,
  landing page and methodology page. Numbers agree across `ml/artifacts/cag-gnn-v1/metrics.json`,
  `model-card.json`, `docs/model-card.md` and `docs/evaluation-report.md`.
- **Artifact files** (`ml/artifacts/cag-gnn-v1/`): `model.pt`, `vocab.json`, `config.json`,
  `thresholds.json`, `metrics.json`, `model-card.json`, `manifest.json`. `manifest.json` holds
  SHA-256 checksums of the four inference files and is verified on every `load_scorer()`; a
  missing or tampered file yields an honest `MODEL_UNAVAILABLE` / skipped functions:

  | File | SHA-256 (prefix) |
  |---|---|
  | `model.pt` | `fa3846d229d0…` |
  | `vocab.json` | `c2e6723a8467…` |
  | `config.json` | `d36d5f0ad8ee…` |
  | `thresholds.json` | `1f08260835f4…` |

  `metrics.json`, `model-card.json` and `manifest.json` are not self-hashed.

- **Reproduce:** `ml/data/download.py` → `ml/training/preprocess.py` → `ml/training/train.py
  --threads 1 --run-ablation`; see `ml/data/README.md`, `docs/evaluation-report.md` and the W6
  handoff. Training takes about 70 s on CPU; preprocessing about 2 minutes.

### What a real scan of `fixtures/sample-project` produces

Recorded in W12 against a live uvicorn + PostgreSQL 16 stack with real Semgrep 1.190.0, Bandit
1.9.4 and the committed artifact: terminal status `partial` (stage `done`, progress 100), 16
findings (7 Bandit, 9 Semgrep), 9 C/C++ functions → 8 `scored` (4 low, 4 high) and 1 `skipped`
(`buffer.c::cleanup_example`, diagnostic `UNSUPPORTED_CONSTRUCT` for `goto`), `graph_mode: full`,
no external assets in the HTML report. Risk bands are demo signals (see the caveat above).

## Free deployment

Runtime needs **no paid plan, API key or LLM**. The original target — a free Hugging Face CPU
Docker Space + Neon free Postgres — hit a real constraint: on 2026-12-28 Docker Spaces on
personal free HF accounts required a paid PRO plan. The runbook in
[`docs/deploy-free.md`](docs/deploy-free.md) therefore records:

1. **Neon free Postgres** steps (project, connection string with `?sslmode=require`, pooling
   note) — free tier, user account required.
2. **Hugging Face Docker Space** steps *only if a free route exists on the day* — never pay;
   Docker Spaces need the Dockerfile at the repo root and the Space README front matter.
3. **Free backup route:** local Docker Compose + Cloudflare Quick Tunnel (temporary public HTTPS
   URL, no account) for a demo, with other free container hosts listed as "verify before use".
4. Cold-start/warming guidance, and `scripts/smoke_public.py --base-url <public-url>` for the
   public smoke check.
5. **Verified persistent free route (2026-12-31):** Neon Free Postgres + Render Free Web
   Service (`docker/Dockerfile`, four env vars) at
   `https://codeguardian-ai-5sfx.onrender.com/` — see `docs/deploy-free.md` §e.3.

The Hugging Face Docker Space route was not used (Docker Spaces were paid on personal free
accounts as of 2026-12-28). On 2026-12-31 the persistent free deployment was verified live:
after a Render reliability fix (`6a1a39d`, CI run `52994809723` all four jobs success) that
made health checks torch-free and bounded scan resources (lazy PyTorch import, single-thread
Torch/BLAS, Semgrep `--jobs=1 --max-memory=256`), public `/api/v1/health` returned HTTP 200
`status: "ok"` (database, worker, model `cag-gnn-v1`, semgrep `1.190.0`, bandit `1.9.4`),
and `scripts/smoke_public.py` against the public URL exited 0 with all 11 checks ok
(`health_ms` 357.1; paste scan 7.79 s `completed`, 4 findings; files scan 59.27 s `partial`,
5 files, 16 findings, 9 C/C++ functions: 8 scored 4 low / 4 high + 1 skipped `goto`
diagnostic). Before that fix, the same free instance returned `degraded` health and restarted
during the files scan (`SERVER_RESTARTED`); the underlying cause was not confirmed without
Render logs, and the free instance remains small and spins down on idle (cold start ~70–110 s;
never pay to upgrade). Full evidence and caveats are in `docs/deploy-free.md` §e.3 and
`docs/handoffs/W12.md`.

Earlier, on 2026-12-30, the free backup route was exercised end to end on a
Windows host (Docker Engine 29.10.2, Compose v5.8.1, cloudflared 2026.12.2): local Compose stack
plus Cloudflare Quick Tunnel `https://arguments-domains-passion-predictions.trycloudflare.com`
(ephemeral; DNS provisioning took several minutes after tunnel creation). Public checks passed:
`/` and `/login` returned the SPA HTML with CSP/security headers, unknown `/api/v1/nope` returned
JSON 404, and `scripts/smoke_public.py --base-url <public-url> --fixture-dir fixtures/sample-project`
exited 0 with all 11 checks ok (`health_ms` 760.4, scan 2.6 s `completed`, files scan 5.64 s
`partial`, 9 functions: 8 scored / 1 skipped). A production profile (`ENV=production`,
`COOKIE_SECURE=true`) was also checked over the same HTTPS tunnel: startup logged
`env=production ... cookie_secure=True`, register returned `Set-Cookie: ... HttpOnly; ...; Secure`,
and the public smoke again passed 11/11 (exit 0, `health_ms` 1040.5, files scan 5.34 s); the
default development profile was restored afterwards. The Quick Tunnel URL is temporary and
changes on every run; commands and the full record are in `docs/handoffs/W12.md` and
`docs/deploy-free.md`.

## Known limitations

- **GNN quality:** `cag-gnn-v1` is near random (ROC-AUC 0.5311, 95% CI 0.4910–0.5678; accuracy
  0.5078 vs majority 0.5589, bag-of-tokens logistic 0.5211); risk bands are a research/demo
  signal only.
- **CAG coverage:** supported C subset; `goto`, some declarations/expressions and pointer,
  field and array data flow are omitted; unsupported functions are skipped with diagnostics.
- **SAST scope:** 18 original Semgrep rules (9 JS/TS, 9 C/C++) plus Bandit's Python checks; this
  is a curated subset, not exhaustive taint analysis. Bandit may emit multiple findings for one
  line.
- **Worker:** single in-process thread and in-memory queue; a restart fails in-flight scans
  (`SERVER_RESTARTED`). No horizontal scaling; one Uvicorn process only.
- **Deployment:** GitHub Actions CI runs backend, frontend, browser E2E (added 2026-12-31) and
  Docker image build jobs; run `52994809723` at `6a1a39d` (Render reliability fix),
  `52984035853` at `90ecea5`, `52983463117` at `d97d523` (expanded 10-test E2E suite) and
  `52925210616` at `de128ff` (release notes) passed all four, as did `52891943962` at
  `a7666c7` (earlier `52767461004` at `627a7e6`, `52738303373` at `e43c313` and `52677930304`
  at `c41a152`).
  Local Docker Compose was verified on 2026-12-30 (image build,
  `docker compose up --build`, health, smoke 11/11, E2E 5/5, restart idempotency); after the
  P0-1 recalibration the Playwright E2E assertions were updated to the current disclosure copy
  and re-run against a local uvicorn + portable PostgreSQL 16 stack on 2026-12-31 (**5 passed,
  22.6 s**). After adding the canvas, report/PDF, mobile and axe specs the full suite passed
  locally on 2026-12-31 (**10 passed, 57.2 s**, two consecutive runs), with backend **565
  passed** and frontend **22 files / 214 tests** + build green. The free backup route (local Compose + Cloudflare
  Quick Tunnel) was verified publicly on 2026-12-30: public health 200, SPA `/` and `/login` with
  security headers, JSON API 404, and public smoke **11/11 exit 0** in both the default
  development profile and a temporary production profile (`ENV=production`,
  `COOKIE_SECURE=true`, `Secure` cookie); the Quick Tunnel URL is temporary and changes each
  run. **Persistent free hosting** (Neon Free Postgres + Render Free Web Service) is live at
  `https://codeguardian-ai-5sfx.onrender.com/`: after fix `6a1a39d` the public health check
  returned `status: "ok"` and public smoke passed **11/11 exit 0** (paste 7.79 s; 5-file files
  scan 59.27 s `partial`, 16 findings, 9 functions: 8 scored / 1 skipped). The free Render
  instance is small, spins down on idle (cold start ~70–110 s) and previously restarted during
  a files scan (`SERVER_RESTARTED`) for an unconfirmed cause; it is fine for a demo but not a
  high-availability service, and upgrades are never purchased. Exact commands and evidence are
  in `docs/deploy-free.md`.
- **Browser coverage:** Playwright E2E runs in headless Chromium (10 tests: journeys, Cytoscape
  canvas pixel probe + repaint on selection, printable report iframe + Chromium A4 `page.pdf()`
  output, 390×844 touch-emulated mobile viewport, axe-core WCAG 2.0/2.1 A+AA scan). Limits:
  the native browser Print dialog and cross-browser print CSS are not automated (print is
  stubbed and PDF output is checked only for valid bytes/pages, not pixel layout); the
  Cytoscape check is a pixel probe, not screenshot-baseline visual regression; mobile coverage
  is viewport/touch emulation, not a real device; axe-core is an automated subset, not a full
  WCAG 2.2 or manual screen-reader audit.
- **UI state:** findings filters and pagination are component-local; `?finding=` deep links only
  resolve within the first 100 findings. `?tab=` and `?function=` are URL-persisted.
- **Frontend bundle:** code-split into vendor, CodeMirror, Cytoscape and language chunks (largest
  451.96 kB, no >500 kB warning); route-level lazy loading was tried and reverted because a
  polling fake-timer test in `ScanWorkspacePage.test.tsx` failed.
- **Uploads:** client-side validation is convenience only; the backend is authoritative.
- **ZIP:** rejected with `ZIP_UNSUPPORTED` (deferred to the full project).

## Deferred features (workstreams.md §5.6)

GitHub OAuth / repository import, ZIP upload, LLM-generated explanations, CodeBERT or other
pretrained code models, dark mode, email verification / password reset, multi-worker
Redis/Celery queue, server-side PDF generation, CWE-specific ML classification, improving GNN
accuracy beyond the prototype, broader language coverage, and any paid hosting or paid API.

## Documentation map

- [`docs/architecture.md`](docs/architecture.md) — components, data flow, scan sequence, ownership,
  decision log.
- [`docs/demo-script.md`](docs/demo-script.md) — 5–8 minute graduation demo walkthrough.
- [`docs/deploy-free.md`](docs/deploy-free.md) — zero-budget deployment runbook.
- [`docs/evaluation-report.md`](docs/evaluation-report.md), [`docs/model-card.md`](docs/model-card.md)
  — dataset, training, metrics and honest limitations.
- [`docs/sast-rules.md`](docs/sast-rules.md) — the 18 Semgrep rules and Bandit mapping.
- [`docs/cag-design.md`](docs/cag-design.md) — CAG schema and builder design.
- [`docs/contracts/`](docs/contracts/) — API, database, analyzer/ML, frontend contracts and
  decisions (`DECISIONS.md`).
- [`docs/workstreams.md`](docs/workstreams.md) — frozen workstream plan (v1.1 change note).
- [`docs/handoffs/`](docs/handoffs/) — W0–W12 handoffs; W12 has the release evidence.

## Release notes

- [`docs/releases/prototype-v0.2.md`](docs/releases/prototype-v0.2.md) - post-release hardening:
  model honesty/calibration, Docker and CI fixes, browser E2E in CI, MIT license, expanded
  browser/UI coverage (canvas pixels, print/PDF, mobile viewport, axe accessibility) and
  verified evidence (2026-12-31).

## License

This project is licensed under the **MIT License** — see [`LICENSE`](LICENSE).
Third-party components and their licenses are summarized in
[`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).

The Devign / CodeXGLUE dataset is **not redistributed** in this repository (raw and processed data
are git-ignored; the Microsoft CodeXGLUE repository is MIT and the Hugging Face mirror metadata
lists `c-uda`). Dependencies keep their own licenses: Bandit (Apache-2.0), Semgrep
(LGPL-2.1-or-later, invoked as a separate binary), PyTorch (BSD-3-Clause), FastAPI (MIT),
Starlette (BSD-3-Clause), psycopg (LGPL-3.0), argon2-cffi (MIT), tree-sitter / tree-sitter-cpp
(MIT), React, Cytoscape and CodeMirror (MIT), TypeScript and Playwright (Apache-2.0), Vite and
Vitest (MIT), `@axe-core/playwright` / axe-core (MPL-2.0, E2E devDependency only). See
[`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) for versions and details.
