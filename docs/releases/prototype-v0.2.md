# CodeGuardian AI - Prototype v0.2

- **Release date:** 2026-12-31
- **Tag:** `prototype-v0.2`
- **Previous release:** `prototype-v0.1` at `c6ea6ce` (tag left unchanged)
- **Code range:** `c6ea6ce..930b0a8` plus this documentation-only release commit
- **Repository:** <https://github.com/DavidFincher04/codeguardian-ai>

This is a post-release hardening release of the zero-budget Computer Science Engineering
graduation prototype: a web source-code review platform with Bandit + Semgrep OSS static
analysis, a CAG-inspired statement-level GNN over C/C++ functions, deterministic
explanations, scan history, analytics and downloadable JSON / printable HTML reports.

## Honest headline

- Static analysis findings are **real deterministic rule matches**: Bandit 1.9.4 for Python,
  and Semgrep 1.190.0 with 18 original local rules (9 JavaScript/TypeScript, 9 C/C++).
- The CAG-GNN risk score is a **demonstration signal, not a working vulnerability detector**.
  On its held-out test split (900 C/C++ functions from Devign / CodeXGLUE), `cag-gnn-v1` is
  near random: ROC-AUC **0.5311** (95% CI 0.4910-0.5678), accuracy **0.5078** (95% CI
  0.4744-0.5389), which is below the majority-class baseline (**0.5589**) and the
  bag-of-tokens logistic baseline (**0.5211**).
- Risk bands are labelled as demonstration signals in the UI, reports and model card
  (`High (demo)`, `Insufficient evidence`, `Not scored`).

## Model evaluation (`cag-gnn-v1`)

| Metric | Value |
| --- | ---: |
| Accuracy | 0.5078 |
| Precision | 0.4523 |
| Recall | 0.5491 |
| F1 | 0.4960 |
| ROC-AUC | 0.5311 |
| PR-AUC | 0.4707 |
| Brier score | 0.2471 |
| Majority-class baseline accuracy | 0.5589 |
| Bag-of-tokens logistic baseline accuracy | 0.5211 |
| Bag-of-tokens logistic baseline ROC-AUC | 0.5218 |

Confusion matrix on the 900-function test split: TN 239 / FP 264 / FN 179 / TP 218.
Bootstrap 95% CIs (1000 resamples, seed 42): accuracy 0.4744-0.5389, F1 0.4529-0.5343,
ROC-AUC 0.4910-0.5678, PR-AUC 0.4261-0.5257. See
[`docs/model-card.md`](../model-card.md) and [`docs/evaluation-report.md`](../evaluation-report.md).

## What changed since `prototype-v0.1`

### Model honesty and calibration (P0-1)

- Added validation-only scalar temperature scaling (`T = 3.894711`; `p = sigmoid(logit / T)`).
- Re-derived thresholds on validation only: `low_max = 0.46`, `high_min = 0.47`
  (`low`: `p < 0.46`, `medium`: `0.46 <= p < 0.47`, `high`: `p >= 0.47`). The test split was
  evaluated once after calibration and thresholds were frozen.
- Added bootstrap confidence intervals, majority and bag-of-tokens logistic baselines, an
  AST-only ablation and per-project breakdowns by re-running the deterministic evaluation
  pipeline.
- Updated UI, JSON/HTML report wording and the model card so risk bands are consistently
  presented as demonstration signals.

### Docker and Compose hardening

- Runtime container runs as non-root `appuser`; `/app/backend`, `/app/frontend/dist` and
  `/app/ml` are read-only to it (verified in-container).
- Compose publishes PostgreSQL only on `127.0.0.1:${POSTGRES_PORT:-5433}:5432` to avoid
  collisions with a local PostgreSQL on 5432; `docker-compose.override.yml` is git/docker
  ignored.
- Fixed the Docker frontend build stage to copy the shared repository-root `fixtures/`
  directory, and added clearer Docker build failure annotations.
- Verified locally on 2026-12-30 (Docker Desktop 4.103.0 / Engine 29.10.2 / Compose v5.8.1):
  image build (~2.19 GB), `docker compose up --build`, health 200 with database, worker,
  model, Semgrep and Bandit all `ok`, `scripts/smoke_public.py` 11/11, Playwright E2E 5/5,
  and idempotent `docker compose restart app` with the named volume preserved.

### License

- Added the MIT `LICENSE` and `THIRD_PARTY_NOTICES.md` (commit `bc7a3a8`). Raw and processed
  Devign / CodeXGLUE data remain git-ignored and are not redistributed.

### CI and browser E2E

- `.github/workflows/ci.yml` now runs four jobs on free GitHub-hosted runners (no secrets, no
  paid runners):
  1. **backend** - Python 3.12 + `postgres:16` service, CPU PyTorch, `requirements-tools.txt`,
     `alembic upgrade head`, full `pytest -q`.
  2. **frontend** - Node 20, `npm ci`, `npm run build`, `npm test -- --run`.
  3. **e2e** - builds the SPA, applies migrations to `postgres:16`, starts uvicorn serving the
     built SPA with the real Semgrep/Bandit/model artifact, installs Chromium and runs the
     Playwright suite; diagnostics upload on failure.
  4. **docker** - `docker build -f docker/Dockerfile .` only (no push, no registry login).
- Updated two stale Playwright assertions to the current P0-1 disclosure copy and re-ran the
  suite locally on 2026-12-31 against uvicorn + built SPA + portable PostgreSQL 16:
  **5 passed (22.6 s)**, exit 0.
- Latest verified CI runs on `main` before this documentation-only release commit:
  - run `52891943962` at `a7666c7`: all four jobs passed;
  - run `52892342863` at `930b0a8`: all four jobs passed.

### Post-P0-1 test and build evidence (at release commit `de128ff`)

| Check | Result |
| --- | --- |
| Backend `pytest -q` (fresh PostgreSQL test DB) | 564 passed, 1 warning |
| Frontend `npm test -- --run` | 22 files / 214 tests passed |
| Frontend `npm run build` | exit 0; largest chunk `cytoscape` 451.96 kB |
| Playwright E2E (local uvicorn + built SPA + portable PostgreSQL 16) | 5 passed (22.6 s) |
| `scripts/smoke_public.py` (local and temporary public tunnel) | 11/11 checks ok, exit 0 |
| Frozen-contract diff vs `foundation-v0` | only `docs/contracts/DECISIONS.md` |

Release-era `prototype-v0.1` evidence (kept as historical): backend 535 passed, frontend
21 files / 211 tests passed, E2E 5 passed (21.1 s), smoke 11/11.

### Post-release browser/UI coverage (2026-12-31, after `prototype-v0.2`)

Added after the `prototype-v0.2` tag/release was published; the tag and release stay at
`de128ff`, and these are follow-up commits on `main`.

- **Playwright suite expanded to 7 specs / 10 tests** (headless Chromium):
  - `graph-canvas.spec.ts` - pixel probe of Cytoscape's layered canvases (painted layers,
    opaque pixels, distinct colours, painted bounding box, per-layer hashes), then selects the
    top-attention node and asserts the canvas signature changes.
  - `report-print.spec.ts` - stubs `window.print` before the printable iframe loads, asserts
    **Print / Save as PDF** loads the same-origin report iframe and calls print once per click
    (reusing the iframe on the second click), and renders `/api/v1/scans/<id>/report?format=html`
    with headless Chromium `page.pdf()` (A4, print backgrounds), asserting `%PDF-`, >10 KB and
    at least two page objects.
  - `mobile.spec.ts` - 390×844 touch viewport across public pages, auth, dashboard, a C-source
    paste scan, workspace tabs, report and methodology; asserts no horizontal overflow, touch
    targets ≥23.5 px inside the viewport, and skip-link focus to `#main`.
  - `accessibility.spec.ts` - `@axe-core/playwright` 4.14.1 (MPL-2.0, `e2e/` devDependency
    only) runs axe-core `wcag2a`, `wcag2aa`, `wcag21a`, `wcag21aa` under reduced motion across
    public and authenticated pages and asserts zero violations.
- **Real defects fixed while adding these checks:**
  - **Report print iframe blocked by CSP:** successful `GET`/`HEAD
    /api/v1/scans/<id>/report?format=html` responses now allow same-origin framing only
    (`frame-ancestors 'self'`, `X-Frame-Options: SAMEORIGIN`); JSON reports, 401/404 errors and
    the SPA keep `frame-ancestors 'none'`/`DENY`. Covered by the new backend test
    `test_report_html_allows_only_same_origin_framing`.
  - **CodeMirror contrast and reachability:** replaced the bundled One Dark syntax theme with an
    accessible dark theme/highlight style (all syntax colours ≥4.5:1 on `#0f172a` and the
    highlighted-line tint), set the placeholder to `var(--color-text-subtle)`, and made the
    read-only code scroll region keyboard/screen-reader reachable (`tabIndex=0`,
    `role="region"`, `aria-label="Code viewer for <file>"`).
  - **Contrast token:** `--color-risk-medium` / `riskBandColors.medium` darkened from `#b45309`
    to `#a64a08` (5.22:1 on the soft background; previously 4.49:1).
  - **Accessible names:** graph-table edge button label changed to `Inspect edge …` and the
    redundant `aria-label` removed from the visible **Print / Save as PDF** button (axe
    `label-content-name-mismatch`); matching frontend assertions updated.
  - **E2E rate limit:** the CI `e2e` job sets `RATE_LIMIT_ENABLED=false` for the test stack only
    (fresh user per spec from one loopback IP); rate limiting remains covered by backend tests.
- **Evidence (2026-12-31, local uvicorn + built SPA + portable PostgreSQL 16):**
  - Backend `pytest -q`: **565 passed**, 1 warning, 91.98 s, exit 0.
  - Frontend `npm test -- --run`: **22 files / 214 tests passed**; `npm run build` exit 0.
  - Playwright E2E: **10 passed (57.2 s)**, exit 0, in two consecutive full local runs.
  - CI: commit `d97d523` on `main`; GitHub Actions run `52983463117` passed all four jobs
    (Backend tests, Frontend build and tests, Browser E2E, Docker image build).
- **Limits:** the native browser print dialog and cross-browser print CSS/pixel layout are not
  automated (print is stubbed; PDF output is checked for valid bytes/pages only); the Cytoscape
  check is a pixel probe, not screenshot-baseline visual regression; mobile coverage is
  Chromium touch emulation, not a real device; axe-core is an automated subset, not a full
  WCAG 2.2 or manual screen-reader audit.

### Temporary public demo verification

- On 2026-12-30, local Docker Compose plus a Cloudflare Quick Tunnel (`cloudflared` 2026.12.2,
  ephemeral URL) was verified publicly: health 200, SPA `/` and `/login` with security
  headers, JSON 404 for an unknown API route, and `scripts/smoke_public.py` 11/11 exit 0.
- A temporary production profile (`ENV=production`, `COOKIE_SECURE=true`) showed
  `HttpOnly; Secure` session cookies and smoke 11/11 exit 0.
- The Quick Tunnel URL is **ephemeral** and changes on each run. No permanent public
  deployment is hosted.

## Deployment status and limitations

- **No permanent public URL.** The zero-budget runbook is
  [`docs/deploy-free.md`](../deploy-free.md). Hugging Face Docker Spaces required a paid plan
  on personal free accounts when checked on 2026-12-28, so this project does not use them.
  A Neon + free container host deployment has not been executed (no accounts); the verified
  fallback remains local Docker Compose + Cloudflare Quick Tunnel with a temporary URL.
- **GNN quality:** near-random ranking on the grouped held-out split; risk bands are
  demonstration signals only and must not be used for security decisions.
- **Scope:** submitted code is analysed as text only and is never executed or compiled; there
  is no LLM, ZIP upload, GitHub OAuth/repo import, server-side PDF generation or multi-worker
  queue; the in-process worker marks in-flight scans failed after a restart
  (`SERVER_RESTARTED`).
- **Release commit:** this release commit adds release documentation and status lines only;
  application code is identical to `930b0a8`, which passed all four CI jobs in run
  `52892342863`.

## Documentation

- [`README.md`](../../README.md) - overview, quick start, honest caveats and limitations.
- [`docs/handoffs/W12.md`](../handoffs/W12.md) - integration, release and verification record.
- [`docs/model-card.md`](../model-card.md) and
  [`docs/evaluation-report.md`](../evaluation-report.md) - dataset, metrics and limitations.
- [`docs/deploy-free.md`](../deploy-free.md) - zero-budget deployment runbook.
- [`LICENSE`](../../LICENSE) and [`THIRD_PARTY_NOTICES.md`](../../THIRD_PARTY_NOTICES.md).
