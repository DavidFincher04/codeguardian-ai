# CodeGuardian AI — Graduation Demo Script (5–8 minutes)

- Release: `prototype-v0.2` (post-release hardening, 2026-12-31; initial `prototype-v0.1`, 2026-12-29)
- Audience: graduation committee / project evaluators
- Goal: show a real, working three-layer prototype — SAST, CAG-inspired GNN, deterministic
  results/reports — and state its limits honestly before anyone asks.
- Before the demo: warm the running instance (open `/api/v1/health` and run one throwaway scan),
  so cold start or first-tool startup does not eat demo time. Have `fixtures/sample-project/`
  ready on the desktop, and a second browser profile or private window for the ownership check
  if you plan to show it.

> Replace each `[SCREENSHOT: ...]` line with the captured image after the demo run. Capture
> screenshots with the real seeded/created data; do not mock UI states.

---

## 0. Opening — what it is (0:00–0:30)

**Say:** "CodeGuardian AI is a zero-budget web platform that reviews source code in three
layers: deterministic static analysis with Bandit and Semgrep, a CAG-inspired graph neural
network over C/C++ functions, and deterministic results, reports and analytics. It runs as one
Docker container with FastAPI, PostgreSQL and a React SPA, and uses no paid API, no LLM and
never executes the submitted code."

**Show:** landing page `/` and the health badge/claims, or the architecture diagram from
`docs/architecture.md`.

- Layer 1: SAST (Bandit for Python; 18 local Semgrep rules for JS/TS and C/C++).
- Layer 2: CAG builder + `cag-gnn-v1` risk scorer for C/C++.
- Layer 3: stored findings/functions/graphs → workspace, JSON/HTML report, analytics, model card.

`[SCREENSHOT: landing page with three-layer overview]`

---

## 1. Register, dashboard and login (0:30–1:10)

1. Open `/register`, create an account (`demo-<timestamp>@example.com`, any display name, strong
   password). You land on `/app`.
2. Point out the **empty dashboard state** and the "New scan" call to action.
3. Click **Sign out**, then try to sign in with the wrong password — show the accessible error
   alert ("Invalid email or password" style, no account enumeration, no stack trace).
4. Sign in with the correct password and return to `/app`.

**Say:** "Sessions use an `HttpOnly`, `SameSite=Lax` cookie signed with HS256; no token is stored
in JavaScript or returned in JSON. Every scan is owned by the user who created it — another
account receives a 404 on every scan URL and API route."

`[SCREENSHOT: dashboard empty state]`
`[SCREENSHOT: wrong-password error alert]`

---

## 2. Paste a Python snippet — SAST layer (1:10–2:20)

1. Open **New scan → Paste code**. Keep `snippet.py` and paste a deliberately vulnerable
   snippet (e.g. `subprocess.call(user_input, shell=True)`, `hashlib.md5(...)`, a hardcoded
   password, or paste `fixtures/sample-project/vulnerable.py`).
2. Submit. You land on `/app/scans/:id`. Show the status badge moving through the pipeline
   (`detecting → sast → cag → scoring → summarizing → done`), then terminal `completed`.
3. Open the **Findings** tab. Show the finding rows: severity badge, title, rule id, `file:line`,
   CWE and source `bandit`.
4. Open one finding. Show:
   - the deterministic **explanation** and **remediation**,
   - the **evidence** snippet,
   - the read-only **CodeMirror viewer** jumping to and highlighting the reported lines,
   - that any HTML in the source/evidence is rendered as text, not executed.

**Say:** "Layer 1 is deterministic: Bandit runs with a fixed argv, no shell, a timeout and an
allow-listed environment inside a per-scan temp directory. Each finding gets its explanation
from a local rule index — no LLM. Submitted code is only ever read as text."

- Paper link: this layer is the baseline the GNN is compared against — rule-based static
  analysis finds local patterns; it does not learn program semantics.

`[SCREENSHOT: paste scan workspace with pipeline complete]`
`[SCREENSHOT: findings list]`
`[SCREENSHOT: finding detail with code highlight]`

---

## 3. Upload the mixed-language project — C/C++ functions and risk bands (2:20–3:30)

1. **New scan → Upload files**, choose all five files from `fixtures/sample-project/`
   (`vulnerable.py`, `app.js`, `utils.ts`, `safe.c`, `buffer.c`). Mention the limits shown in
   the UI: 20 files, 1 MB total, supported extensions, no ZIP.
2. Submit and wait for the terminal status. It is **`partial`**, not `completed` — this is
   deliberate honesty: `buffer.c::cleanup_example` is skipped with an `UNSUPPORTED_CONSTRUCT`
   diagnostic because it uses `goto`. Show the diagnostics banner.
3. On **Overview**, show the summary: 16 findings (7 Bandit, 9 Semgrep), findings by severity,
   source and language, top CWEs, functions by risk band (with the demo-signal caveat and the
   "Insufficient evidence" row for skipped/failed functions), files and diagnostics.
4. Open **Functions**. Nine C/C++ functions are listed: 8 `scored` and 1 `skipped`
   (`cleanup_example`, shown as "Not scored") with its diagnostic. Show risk band and score
   (high bands read "High (demo)").

**Say:** "Layer 2 starts here. Each C/C++ function is parsed into a statement-level
Control-Attention Graph. The GNN scores each function for security-defect risk and returns
attention weights. Eight of nine functions scored here — four low and four high — and I want to
be direct about why that is not a success claim: on its held-out test split the model's ROC-AUC
is 0.5311 (95% CI 0.4910–0.5678) and accuracy 0.5078, below the 0.5589 majority baseline and a
simple bag-of-tokens logistic baseline at 0.5211. We report risk bands as a demonstration
signal, not a working vulnerability detector, and the model card says exactly that."

`[SCREENSHOT: upload form with five fixture files]`
`[SCREENSHOT: partial scan overview with diagnostics banner]`
`[SCREENSHOT: functions table with scored/skipped and risk bands]`

---

## 4. Graph Explorer — CAG structure, attention and table fallback (3:30–4:50)

1. From a scored C/C++ function choose **Open Graph Explorer** (or open `/app/scans/:id/graph`
   and pick a function in the picker; `?function=` is URL-persisted).
2. Show the **Cytoscape graph**: node shapes/colours by node kind (12 kinds, synthetic ENTRY and
   EXIT distinct), edges coloured by family, dashed non-CFG edges. Toggle edge types (e.g. hide
   `data`/`postdom` or `cfg`) and show the graph update.
3. Select a node in the canvas and show the **inspector**: full label, node kind, location,
   incoming/outgoing edges, and attention weight. Point out node size scaling with attention.
4. Switch to the **table fallback** (nodes/edges table) and show the same data is reachable by
   keyboard/screen reader. Show the **attention focus** control and the layout selector
   (Hierarchy / Force), Fit / Zoom / Reset.

**Map to the CAG paper (Devign / Zhou et al., 2019):** the paper learns from a code graph that
combines AST, control-flow and data-flow semantics and uses graph-level pooling to predict
whether a function contains a defect. Our CAG-inspired graph keeps statement-level nodes and
six directed edge families (`ast`, `cfg`, `control`, `data`, `dom`, `postdom`), including
control and post-dominator edges, and our GNN uses relation-aware message passing with
attention pooling so each node gets a normalized attention weight. Unlike the paper, we do not
pretrain or use a full compiler-grade data-flow graph: pointer/field/array data flow is omitted
and unsupported constructs are skipped, which is one reason the measured quality is weak.

`[SCREENSHOT: graph explorer canvas with inspector open]`
`[SCREENSHOT: graph table fallback]`

---

## 5. Report, analytics and methodology (4:50–6:10)

1. **Report tab** on the files scan:
   - Click **Download JSON** and open the file: show `report_version: "1.0"`, scan metadata,
     summary, findings, functions, diagnostics, methodology statement and model-card summary.
   - Click **Open printable HTML**: show the self-contained printable report (inline CSS, no
     scripts, no external assets), then **Print / Save as PDF**, which loads that report into a
     hidden same-origin iframe and calls the browser print dialog. Note that PDF generation is
     the browser's Print → Save as PDF, not a server-side PDF. (E2E stubs `window.print` and
     validates a headless-Chromium A4 `page.pdf()` output; the native dialog itself is not
     automated.)
2. Go back to **Dashboard** `/app`: show totals, findings by severity/language, top CWEs,
   high-risk functions and the recent-scans table including both scans (paste + files).
3. Open **`/methodology`**: show the live model card from
   `GET /api/v1/meta/model-card` — model version `cag-gnn-v1`, dataset provenance (Devign /
   CodeXGLUE, not redistributed), graph schema (12 node kinds, 6 edge types, builder 1.0.0),
   training configuration, validation-fitted temperature calibration (`T = 3.894711`),
   validation-selected thresholds (low < 0.46, high ≥ 0.47), held-out metrics table (accuracy
   0.5078, F1 0.4960, ROC-AUC 0.5311, PR-AUC 0.4707), bootstrap 95% CIs, majority baseline
   0.5589, bag-of-tokens logistic baseline (accuracy 0.5211), limitations and the explicit
   statement that this is a demonstration signal only. Show the rules summary: Bandit enabled,
   18 Semgrep rules.

**Say:** "Layer 3 is deterministic. The report is generated from stored rows, so it cannot
invent a finding. The HTML is escaped and self-contained; the CSP allows its inline styles but
blocks scripts and external assets. Every number on this page comes from the committed
`metrics.json` and model card."

`[SCREENSHOT: report tab with JSON/HTML actions]`
`[SCREENSHOT: printable HTML report first page]`
`[SCREENSHOT: dashboard with two scans and analytics]`
`[SCREENSHOT: methodology page model card metrics and limitations]`

---

## 6. Honest limitations and zero-budget deployment (6:10–7:00)

**Say (pick the points that match your audience):**

- **Model quality:** near-random on the held-out split (ROC-AUC 0.5311, 95% CI 0.4910–0.5678;
  accuracy 0.5078 vs majority 0.5589 and bag-of-tokens logistic 0.5211; F1 0.4960; test bands
  low 341 / medium 77 / high 482 at thresholds 0.46/0.47). It is a research / demonstration
  signal, not a detector, and not a CWE classifier. Improving it (better data, richer CAG,
  stronger model) is full-project work.
- **Coverage:** 18 curated Semgrep rules (9 JS/TS, 9 C/C++) plus Bandit for Python; CAG covers a
  supported C subset and skips `goto`/unsupported constructs with diagnostics.
- **Worker:** single in-process thread and in-memory queue; a restart marks in-flight scans
  `failed` (`SERVER_RESTARTED`); one Uvicorn process, no Redis/Celery.
- **Security posture:** no code execution, fixed-argv subprocesses with timeouts and sanitized
  env, ownership 404s on every scan route, rate limits, upload limits, CSP/security headers,
  `HttpOnly` cookie, artifact manifest hash verification, no secrets or LLM calls.
- **Deployment:** the target was a free Hugging Face CPU Docker Space + Neon free Postgres. On
  2026-12-28 Docker Spaces on personal free HF accounts required a paid plan, so the runbook
  (`docs/deploy-free.md`) never pays: it documents Neon + HF steps if a free route exists, and
  the free backup route — local Docker Compose + Cloudflare Quick Tunnel — for a live demo URL.
  The GitHub Actions CI runs (backend, frontend, browser E2E added 2026-12-31, Docker image
  build) on `main`: run `52891943962` at `a7666c7` passed all four jobs (earlier `52767461004`
  at `627a7e6`, `52738303373` at `e43c313` and `52700306836` at `c123fae`). Local Docker
  Compose was verified on 2026-12-30 (image build,
  `docker compose up --build`, health, smoke 11/11, Playwright E2E 5/5, restart idempotency);
  after P0-1 the E2E assertions were updated to the current disclosure copy and re-run on
  2026-12-31 against local uvicorn + portable PostgreSQL 16 (**5 passed, 22.6 s**). The suite
  was then expanded to 7 specs / 10 tests (Cytoscape canvas pixel probe, printable report
  iframe + PDF bytes/pages, 390×844 touch viewport, axe-core WCAG 2.0/2.1 A+AA) and passed
  locally on 2026-12-31 (**10 passed, 57.2 s**, two consecutive runs); backend **565 passed**,
  frontend **22 files / 214 tests** and build green. The free
  backup route was exercised publicly
  on 2026-12-30: local Compose + Cloudflare Quick Tunnel (cloudflared 2026.12.2, ephemeral URL
  `https://arguments-domains-passion-predictions.trycloudflare.com`) served `/` and `/login` with
  security headers, returned JSON 404 for an unknown API route, and passed
  `scripts/smoke_public.py` **11/11 exit 0**; a temporary production profile (`ENV=production`,
  `COOKIE_SECURE=true`) also passed 11/11 with a `Secure` `HttpOnly` session cookie. The Quick
  Tunnel URL is temporary and changes each run. A persistent free deployment is now live at
  `https://codeguardian-ai-5sfx.onrender.com/` (Neon Free Postgres + Render Free Web Service);
  after fix `6a1a39d` its health returned `status: "ok"` and public smoke passed **11/11 exit 0**
  (paste 7.79 s; 5-file files scan 59.27 s `partial`, 16 findings, 9 functions: 8 scored / 1
  skipped `goto`). Before that fix the free instance reported `degraded` health and restarted
  during the files scan (`SERVER_RESTARTED`); Render's free instance spins down on idle
  (cold start ~70–110 s) and is slow under load, so keep the local Compose + Quick Tunnel route
  ready as a backup and never pay for an upgrade. Exact commands and evidence are in
  `docs/handoffs/W12.md` and `docs/deploy-free.md`.
- **Deferred:** GitHub OAuth/repo import, ZIP upload, LLM explanations, pretrained code models,
  dark mode, password reset/email verification, multi-worker queue, server-side PDF, CWE-specific
  ML classification, broader languages.

**Close:** "The prototype is tagged `prototype-v0.2` (initial integration tag: `prototype-v0.1`). Everything shown is real: real Bandit and
Semgrep findings, real CAG graphs and real inference from the committed artifact, real reports
and honest metrics. The weak model result is reported as measured, not hidden."

---

## 7. Optional backup clips (if time remains or a live step fails)

- **Ownership check (30 s):** in a private window register a second user and open the first
  user's `/app/scans/<id>` URL — show the not-found state (API 404), then delete a scan as the
  owner with the confirmation dialog and show it disappear from the dashboard.
- **Smoke script (terminal):**
  `python scripts/smoke_public.py --base-url http://127.0.0.1:7860 --fixture-dir fixtures/sample-project`
  — prints JSON with `"ok": true`, health checks, scan timings and summary.
- **Health object:** open `/api/v1/health` and point out `database`, `worker`, `model`,
  `semgrep` and `bandit` checks with versions.
- **Pre-recorded fallback:** capture the five E2E-style screenshots above before the demo and
  keep the JSON report and printable HTML report saved locally.

---

## Appendix — Demo checklist

- [ ] Instance running and warmed; `/api/v1/health` status `ok` with all five checks ok
- [ ] Demo account can register/login/logout
- [ ] `fixtures/sample-project/` accessible locally for upload
- [ ] A paste snippet ready (`fixtures/sample-project/vulnerable.py`)
- [ ] Browser zoom/readability checked; screenshots captured with real data
- [ ] JSON + HTML report saved as local fallback
- [ ] Timings rehearsed to fit 5–8 minutes (paste scan ~1 s, files scan ~4 s locally)
- [ ] Honest-limitations slide or sentence ready; no claim that the GNN is a working detector
