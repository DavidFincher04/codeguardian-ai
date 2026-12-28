# CodeGuardian AI — Design & Build Plan

**Version:** v0.4 — 3-week prototype milestone, zero-budget
**Date:** 27 December 2026
**Project:** CodeGuardian AI — a web-based source-code vulnerability review platform using free SAST tools and a CAG-inspired graph neural network

**Source documents read:**
- `Code guardian Ai.pdf` — one-page project abstract (CodeGuardian AI)
- `Code_Aggregate_Graph_Effective_Representation_for_Graph_Neural_Networks_to_Detect_Vulnerable_Code_copy (1).pdf` — Nguyen et al., *Code Aggregate Graph: Effective Representation for Graph Neural Networks to Detect Vulnerable Code*, IEEE Access, vol. 10, 2022, DOI `10.1109/ACCESS.2022.3216395`

**What changed from v0.3:**
- **The 3 weeks are for a prototype, not final project completion.** The goal is to show the supervisor/panel a working implementation of the idea end-to-end: a real website that performs a real scan, produces real findings, builds a CAG and returns a trained GNN risk score. Development continues into the full project after the prototype review.
- **C/C++ for the CAG/GNN core is confirmed by the user.** The paper's language stays; SAST still covers Python, JavaScript/TypeScript and C/C++.
- Prototype scope is now explicitly separated into **must-demonstrate**, **nice-to-have**, and **deferred to the full project** (Section 3). The post-prototype roadmap is Section 3.6.
- Budget remains **strictly zero**: no paid hosting, databases, LLM APIs, domains or paid tools. Prototype runs on free tiers.

**Companion build document:** `codeguardian-ai-component-workstreams.md` (v1.0, parallel build edition) splits this plan into 13 workstreams (W0–W12) with frozen API/DB/analyzer/frontend contracts, file ownership, branch and merge order, handoff format and an integration-agent brief, so each component can be built in its own chat/worktree. If the two documents disagree: the workstreams document governs interfaces, JSON shapes, file ownership and merge order; this plan governs product scope, the CAG/GNN design and the three-week milestone.

**What changed from v0.2 (history):**
- Moved from a browser-only app to a real React + FastAPI + PostgreSQL website; public deployment became one free Docker container plus free Postgres.
- Removed Redis, Celery, paid LLM explanations, GitHub import, CodeBERT and server-side PDF rendering from the prototype.
- Simplified CAG to a statement-level, CAG-inspired graph for a structured C subset, with a small pure-PyTorch GNN and a Day-7 fallback gate.

---

## 1. Executive summary

CodeGuardian AI will be a publicly reachable website. A user can register, log in, paste code or upload source files, wait for an asynchronous scan, read line-level security findings, inspect a function-level CAG risk score and graph, and download a report.

It combines three layers:

1. **Rule-based SAST across languages** — Bandit for Python; our own YAML rules run by Semgrep for JavaScript/TypeScript and C/C++. Findings have file, line, CWE, severity, evidence, a deterministic explanation and a remediation.
2. **CAG-inspired GNN analysis for C/C++ functions** — tree-sitter extracts functions; the backend builds a Code Aggregate Graph from statement-level AST hierarchy, CFG, PDG, dominator tree and post-dominator tree; a trained GNN produces a function-level risk probability and the nodes that most influenced it.
3. **Explainable results** — deterministic explanations only (no LLM), a Graph Explorer with edge-type filters and node inspection, and a methodology/model-card page stating exactly what the model can and cannot do.

**Chosen stack:** React + TypeScript + Vite; Python + FastAPI; PostgreSQL (Neon free tier); Bandit; Semgrep OSS; tree-sitter + NetworkX; PyTorch (CPU); Cytoscape.js; CodeMirror 6; one Docker container on Hugging Face Spaces (free CPU tier); GitHub free.

**Scope principle:** this is a **prototype milestone**, not the finished graduation project. In three weeks it must visibly demonstrate the idea end-to-end on a public URL; completeness, scale, exhaustive rule coverage and polish come in the full project afterwards. The CAG module is a scoped implementation for a structured subset of C, not a claim to reproduce the paper's reported accuracy.

---

## 2. Zero-cost decisions

### 2.1 What we build and what it costs

| Need | Choice | Cost | Notes |
|---|---|---|---|
| Source control / CI | GitHub free | $0 | Public or private repo; CI optional |
| Frontend | React, Vite, TypeScript, React Router, TanStack Query, Tailwind CSS (or plain CSS) | $0 | Open source |
| Editor / code view | CodeMirror 6 | $0 | MIT |
| Graph view | Cytoscape.js | $0 | MIT |
| Backend | FastAPI, Uvicorn, Pydantic, SQLAlchemy, Alembic, psycopg | $0 | Open source |
| Database | Neon free PostgreSQL | $0 | No card expected; verify on Day 1. Local Docker Postgres for development |
| SAST | Bandit; Semgrep OSS with our own rules | $0 | Bandit Apache-2.0; Semgrep OSS engine is free/open source; our rules are original |
| CAG parsing | tree-sitter + tree-sitter-cpp grammar, NetworkX | $0 | Open source |
| ML | PyTorch CPU, NumPy, scikit-learn for metrics | $0 | Train on laptop CPU or free Colab CPU |
| Auth | PyJWT + argon2-cffi | $0 | No email service, no OAuth |
| Public hosting | Hugging Face Docker Space (free CPU) + Neon free Postgres | $0 | One container serves frontend and API |
| Reports | JSON + server-rendered HTML with print CSS ("Save as PDF" in browser) | $0 | Avoids WeasyPrint/Pango dependencies |
| Explanations | Deterministic templates | $0 | No LLM API, no local LLM |
| Testing | pytest, httpx, Vitest (minimal), Playwright | $0 | Keep test suite small and high-value |

**Accounts needed (all free):** GitHub, Hugging Face, Neon (or equivalent free Postgres). Docker Desktop (free personal licence) is recommended for local development so Semgrep runs in the same Linux environment as deployment. If Docker cannot be installed, run backend tests in WSL or use a cloud dev environment; verify on Day 1.

### 2.2 Public deployment

```text
GitHub repo
   │  push to main
   ▼
Hugging Face Docker Space (free CPU, single container)
   ├─ built React SPA served as static files by FastAPI
   ├─ FastAPI /api/v1/*
   ├─ in-process worker thread (one scan at a time)
   └─ PyTorch model artifact loaded from repo
   │
   ▼ outbound TLS
Neon free PostgreSQL (users, scans, findings, graphs)
```

- **One origin, one container:** the React production build is served by FastAPI, so there is no CORS problem and auth cookies are same-site. Vite dev server proxies `/api` to FastAPI during development.
- **No Redis/Celery:** a single background worker thread inside the single Uvicorn process consumes scan IDs from an in-memory queue. Scans are short (seconds to under a minute). On startup, any scan left `queued`/`running` by a restart is marked `failed` with "server restarted - resubmit".
- **Free-tier reality:** free hosts sleep after inactivity and can restart. The first request after sleep is slow; warm the public URL before the viva. The plan does not promise 24/7 uptime.
- **Day 1 smoke test:** deploy a hello-world full-stack container to the chosen free host and connect to Neon before writing features. If the primary free host no longer offers free Docker CPU or asks for a card, switch immediately to the backup chosen that day (for example another free container host, or a temporary Cloudflare quick tunnel from the laptop for the viva). Never add a paid plan.
- **Build details:** Python 3.12, Node 20; CPU-only PyTorch wheel from the official CPU index to keep the image small; Semgrep installed in the Linux image; app listens on port 7860 (Hugging Face default). Secrets live in Space settings, never in git.
- Docker image is provider-neutral, so moving host is only a configuration change.

### 2.3 Why C/C++ stays the CAG language

The alternative was adapting CAG to Python (easier `ast`). I recommend **C/C++ for the graph model** because:

1. It is the paper's own language and graph semantics, so the thesis/viva link is direct and defensible.
2. A ready function-level labelled dataset exists for C/C++ (Devign via CodeXGLUE) and avoids spending days extracting labels from multi-language CVE diffs.
3. The risk is graph construction, and that risk is contained by using a **statement-level CAG**, a structured-C subset, explicit eligibility checks and golden tests. Python adaptation would replace that risk with dataset-building and paper-drift risk.

The site still scans Python, JavaScript/TypeScript and C/C++ through SAST, so it is not a C-only product.

---

## 3. Prototype scope (three weeks) and path to the full project

**Prototype thesis:** deliver a demo-ready, publicly reachable full-stack prototype that proves the idea and the paper connection end-to-end. It is not the complete graduation product. The panel should be able to see: a real scan → real SAST findings → a real CAG built for a C/C++ function → a risk score from a trained GNN → a readable graph and report.

### 3.1 Prototype core — must demonstrate on Day 19

**Accounts and access**
- Register, login, logout, current user, plus a seeded demo account for the presentation.
- Passwords hashed with Argon2id; JWT in an `HttpOnly`, `SameSite=Lax` cookie. No email verification or password reset in the prototype.
- Every scan/finding/function/graph/report request checks ownership through `scan.user_id`.

**Submit a scan**
- Paste code with a filename, or upload one or more files. (ZIP upload is nice-to-have, not core.)
- Limits: total source ≤ 1 MB, ≤ 20 files; allowed extensions only; binaries rejected with a clear message.
- Language detection by extension: `.py`, `.js`, `.jsx`, `.ts`, `.tsx`, `.c`, `.h`, `.cpp`, `.cc`, `.cxx`, `.hpp`. Unsupported files are skipped with a diagnostic.
- Status lifecycle: `queued → running → completed | partial | failed`, with stage text and coarse progress.

**Analysis**
- Python files → Bandit. JavaScript/TypeScript/C/C++ files → our Semgrep YAML rules (minimum 8–10 high-confidence rules, one positive and one negative fixture each).
- Normalize every tool result to one finding schema; templates supply title, CWE, severity, explanation and remediation. Unknown rules get a safe generic template plus the tool message.
- C/C++ files → extract eligible functions → build CAG → run the trained GNN → store probability, risk band, top-attended nodes and graph JSON. Unsupported/failed functions are recorded as skipped/failed with a diagnostic and never crash the scan.
- Never execute or compile submitted code.

**Results and pages**
- Dashboard: scan totals, findings by severity, recent scans, "New scan".
- Scan workspace: status banner/diagnostics, summary, findings list with severity/source/CWE filters, code viewer with line highlighting, finding detail, Functions tab, Graph Explorer tab, report actions.
- Function risk view: name, line span, risk probability/band, graph stats, top-attended statements, link to graph.
- Graph Explorer: Cytoscape canvas, edge-type toggles (AST, CFG, control, data, dominator, post-dominator), node-type legend, top-attention focus, click node → inspector.
- Report: JSON download and printable HTML report (browser "Save as PDF"), including scan metadata, scope/limits, findings, function risks, methodology and model version.
- Methodology/model-card page: CAG explanation, bundled rules, dataset/splits, measured metrics, limitations, citation. Landing and auth pages. Clean, responsive workbench look.

**Evidence that the idea works**
- Offline evaluation with real measured metrics for the full CAG GNN (at minimum a majority-class baseline for context) and a model card; no invented numbers.
- Minimal tests: auth/ownership, CAG golden invariants, normalizers, one Playwright main journey passing locally and a public smoke test.
- README, run instructions, demo script, screenshots or backup screen recording, no secrets committed.

### 3.2 Nice-to-have inside the prototype (cut first if time slips)

- ZIP project upload with safe extraction.
- Semgrep rules beyond the minimum set; Python files also scanned by Semgrep (with dedupe).
- AST-only vs full-CAG ablation / extra seeds / extra model variants (useful for the paper story, but not required to show the prototype works).
- Dashboard analytics cards (top CWEs, language split), history filters, delete-scan polish.
- Graph Explorer table fallback, search, fancy layouts, accessible keyboard refinement.
- Landing page visual polish; account settings/password change; server-generated PDF (ReportLab).

### 3.3 Deferred to the full project (not prototype failures)

- Richer CAG/PDG accuracy: better data-dependence and aliasing handling, more C constructs accepted, larger/cleaner dataset, multiple grouped splits/seeds, calibration, full ablation table, error analysis.
- Comprehensive Semgrep rule library, broader language coverage, dedupe across tools, more explanation templates.
- Production concerns: robust job queue/retries, backups/monitoring, CI, broader unit/integration/E2E suites, load/performance testing, security audit.
- Account/product features: email verification, password reset, refresh sessions, account settings, teams/admin, shareable read-only reports.
- Optional AI/product extensions: GitHub public repo import, server PDF, dark mode, and LLM-assisted explanations **only if** a free/local option or later budget makes it sensible. CodeBERT and other larger models remain future work.
- CAG adaptation to Python/JavaScript; only after the C/C++ version is solid.

### 3.4 Prototype definition of done (Day 19)

1. A free public URL serves the app. A visitor can register or use the demo account; a second account cannot access the first account's scans (tested).
2. A sample project containing Python, JavaScript and C/C++ files can be submitted and produces real findings with file, line highlight, severity, CWE, explanation and remediation.
3. A C/C++ sample produces at least one function risk from the trained GNN, a stored CAG and a working Graph Explorer view.
4. Offline evaluation has real measured metrics for the full CAG model (even if modest), a model card and explicit limitations.
5. JSON + printable HTML report downloads match the UI and include methodology/limitations/model version.
6. The main Playwright journey passes locally and a smoke pass against the public URL succeeds; missing-model/partial-scan diagnostics are visible.
7. Repo contains README/run instructions, demo steps and backup screenshots/video; no secrets committed.

### 3.5 Prototype vs full project

| Dimension | Prototype (three weeks) | Full project (after review) |
|---|---|---|
| Goal | Prove the idea on a public URL; demo to supervisor/panel | Complete, reliable graduation project |
| CAG/GNN | Structured-C statement-level CAG, one trained GNN, held-out metrics | Richer PDG/aliasing, more C constructs, larger data, multiple seeds/ablations |
| SAST | Bandit + 8–10 Semgrep rules | Reviewed rule library, more languages, dedupe, more templates |
| Reliability | Single worker, core tests, free-tier hosting | Robust jobs, CI, broad tests, monitoring/backup |
| Product | Core pages, JSON/print report, methodology | PDF, GitHub import, account flows, richer analytics, accessibility audit |
| Research evidence | Real metrics + model card + initial comparison | Full evaluation, error analysis, user feedback, thesis-ready tables |

### 3.6 Post-prototype roadmap (indicative, re-plan after review)

- **Weeks 4–5 — Stabilise and capture feedback:** record supervisor/panel feedback; harden auth, worker and DB; expand tests and CI; fix prototype rough edges; improve deployment documentation.
- **Weeks 6–8 — Deepen the paper component:** improve PDG data dependences and alias handling; support more C constructs; enlarge and clean the dataset; complete grouped splits, calibration, multiple seeds and baselines/ablations; error analysis and updated model card.
- **Weeks 9–10 — Complete product features:** expand Semgrep rules/languages; add ZIP upload, server PDF, account flows, GitHub public import if still wanted; optional free/local LLM explanations only if feasible; accessibility and UX pass.
- **Weeks 11–12 — Evaluation and thesis:** broader validation, performance/security checks, user testing if possible, final documentation, thesis chapters, demonstration rehearsal.

Exact post-prototype dates and scope will be re-planned once the prototype is reviewed; the full project does not have to stay on the same free-tier limits if resources become available later.

---

## 4. Architecture

```text
Browser (desktop-first, responsive)
  React SPA: Landing, Auth, Dashboard, New scan, Scan workspace,
  Graph Explorer, Report preview, Methodology
        │ same origin, JSON + HttpOnly auth cookie
        ▼
Free Docker host — one container
  FastAPI (single Uvicorn process)
   ├─ /api/v1/*              auth, scans, findings, functions, graphs,
   │                          reports, analytics, meta, health
   ├─ static SPA (built React assets)
   ├─ in-process scan queue ──► worker thread (one scan at a time)
   │                             1. language detection + validation
   │                             2. Bandit (Python) / Semgrep (JS/TS/C/C++)
   │                             3. normalize + explanation templates
   │                             4. tree-sitter → CAG builder
   │                             5. batch CAG → GNN inference
   │                             6. summaries + report data
   └─ model artifact loaded once (weights, vocab, config, threshold)
        │ SQL over TLS
        ▼
Neon free PostgreSQL: users, scans, scan_files, findings, function_analyses
```

**Why this shape:** it keeps every genuine backend responsibility (real SAST processes, graph construction, ML inference, auth, database, report generation) while removing services that add deployment cost and failure modes (Redis, Celery, a second host). One scan at a time is acceptable for a graduation demo.

### 4.1 Backend modules

| Module | Responsibility |
|---|---|
| `app/core` | Settings from env, logging, JWT/cookie helpers, password hashing, error format |
| `app/db` | SQLAlchemy engine/session, declarative base |
| `app/models` | users, scans, scan_files, findings, function_analyses |
| `app/schemas` | Pydantic request/response models |
| `app/api/v1` | auth, scans, findings, functions, reports, analytics, meta, health |
| `app/services` | auth, ownership checks, scan creation, scan summaries, analytics, report builder |
| `app/worker` | in-memory queue, worker thread, startup stale-job cleanup |
| `app/analysis/sast` | language detection, zip validation, Bandit adapter, Semgrep adapter, normalizer, rules/templates |
| `app/analysis/cag` | function extraction, AST nodes/edges, CFG, dominators, PDG, aggregation, limits |
| `app/analysis/ml` | model definition (shared with `ml/`), artifact loader, batched inference |
| `app/reports` | JSON/HTML report builders and Jinja2 templates |

### 4.2 API surface (v1)

| Method | Path | Auth | Purpose |
|---|---|---|---|
| `POST` | `/api/v1/auth/register` | No | Create account and sign in |
| `POST` | `/api/v1/auth/login` | No | Sign in; set HttpOnly cookie |
| `POST` | `/api/v1/auth/logout` | Yes | Clear cookie |
| `GET` | `/api/v1/auth/me` | Yes | Current user |
| `POST` | `/api/v1/scans` | Yes | Create scan from JSON paste or multipart files/zip; `202` with scan ID |
| `GET` | `/api/v1/scans` | Yes | Paginated history for current user (status/language/date filters) |
| `GET` | `/api/v1/scans/{id}` | Yes | Status, progress, summary, diagnostics (polled) |
| `DELETE` | `/api/v1/scans/{id}` | Yes | Delete scan and cascaded data |
| `GET` | `/api/v1/scans/{id}/findings` | Yes | Findings with filters (severity, source, language, CWE) |
| `GET` | `/api/v1/scans/{id}/functions` | Yes | Function analyses without graph payload |
| `GET` | `/api/v1/scans/{id}/functions/{fid}/graph` | Yes | Full CAG JSON plus top nodes |
| `GET` | `/api/v1/scans/{id}/report` | Yes | `format=json` or `format=html` |
| `GET` | `/api/v1/analytics/summary` | Yes | User-scoped totals, severity counts, top CWEs |
| `GET` | `/api/v1/meta/model-card` | No | Model version, metrics, limitations |
| `GET` | `/api/v1/health` | No | DB, worker queue, model artifact, Semgrep availability |

Rules: all resource lookups filter by the authenticated user's ID via `scans.user_id`; return 404 for resources that do not exist or belong to someone else. Consistent error shape: `{code, message, details}` with codes such as `UNSUPPORTED_FILE`, `TOO_LARGE`, `ZIP_UNSAFE`, `PARSE_FAILED`, `MODEL_UNAVAILABLE`, `SCAN_TIMEOUT`.

### 4.3 Data model

```text
users
  id UUID PK; email VARCHAR UNIQUE (lower-cased); password_hash TEXT;
  display_name TEXT NULL; created_at TIMESTAMPTZ

scans
  id UUID PK; user_id FK→users ON DELETE CASCADE;
  status ENUM(queued,running,completed,partial,failed);
  stage TEXT NULL; progress SMALLINT DEFAULT 0;
  source_kind ENUM(paste,files,zip);
  engine_version TEXT; model_version TEXT NULL;
  summary JSONB DEFAULT '{}'; error_message TEXT NULL;
  created_at, started_at, completed_at TIMESTAMPTZ

scan_files
  id UUID PK; scan_id FK→scans ON DELETE CASCADE;
  filename TEXT; language TEXT; size_bytes INT; content TEXT; sha256 CHAR(64);
  diagnostics JSONB DEFAULT '[]'

findings
  id UUID PK; scan_id FK→scans ON DELETE CASCADE; file_id FK→scan_files ON DELETE CASCADE;
  source ENUM(bandit,semgrep); rule_id TEXT; title TEXT; message TEXT;
  explanation TEXT; remediation TEXT; cwe TEXT NULL;
  severity ENUM(critical,high,medium,low,info);
  confidence ENUM(high,medium,low) NULL;
  start_line INT NULL; end_line INT NULL; start_col INT NULL; end_col INT NULL;
  evidence TEXT NULL; metadata JSONB DEFAULT '{}'

function_analyses
  id UUID PK; scan_id FK→scans ON DELETE CASCADE; file_id FK→scan_files ON DELETE CASCADE;
  function_name TEXT; start_line INT; end_line INT;
  status ENUM(scored,skipped,failed);
  risk_probability DOUBLE PRECISION NULL; risk_band ENUM(low,medium,high) NULL;
  graph JSONB NULL; top_nodes JSONB DEFAULT '[]';
  diagnostics JSONB DEFAULT '[]'; model_version TEXT NULL
```

Indexes: `scans(user_id, created_at DESC)`, `findings(scan_id, severity, source)`, `function_analyses(scan_id, status)`. Graphs are returned only from the graph endpoint (not in list/detail payloads). One initial Alembic migration.

### 4.4 Scan lifecycle and failure handling

1. API validates the request (size, count, extensions, zip safety), inserts `scan` + `scan_files`, then enqueues the scan ID.
2. Worker sets `running`, updates `stage` (`detecting`, `sast`, `cag`, `scoring`, `summarizing`) and coarse progress. Frontend polls scan status every 2 seconds.
3. Bandit/Semgrep each run as a subprocess with fixed argument lists (no shell), a temp working directory, JSON output and a timeout (45 seconds per tool). Tool failure becomes a diagnostic; if the other engine produced results, scan can still be `partial`.
4. Findings are normalized and capped (for example 200 stored findings per scan) with a diagnostic if capped.
5. For C/C++ files, each eligible function is processed independently. Functions over the node cap or using unsupported constructs become `skipped` with a reason; unexpected failures become `failed`. If the model artifact is missing/corrupt, CAG scoring is skipped and the scan is marked `partial` with `MODEL_UNAVAILABLE`.
6. Summary computed (counts by severity, CWE, language, source, risk band). Terminal status: `completed` if nothing important was skipped; `partial` if diagnostics/skipped items exist; `failed` only if no useful output could be produced.
7. Startup marks any stale `queued`/`running` scans as `failed` ("server restarted"). Worker catches all exceptions and always writes a terminal status.

### 4.5 SAST, rules and explanations

- **Bandit (Python):** run `bandit -r <tempdir> -f json -q` (or on explicit file paths); map test IDs/names/severity/confidence/line ranges to the finding schema. Python files are not also sent to Semgrep in the prototype to avoid dedupe work.
- **Semgrep (JS/TS/C/C++):** run our local YAML rules with `semgrep --config rules/semgrep --json --metrics=off --disable-version-check` on the supported files; no registry fetch at runtime. Rules are original, small and reviewed against fixtures. Initial target: 12–20 rules covering:
  - JavaScript/TypeScript: `eval`, `new Function`, dynamic `child_process` execution, `innerHTML`/`outerHTML`/`document.write`, `dangerouslySetInnerHTML`, hardcoded secrets, weak hash (`md5`/`sha1`), permissive TLS rejection patterns.
  - C/C++: `gets`, unbounded `strcpy`/`strcat`/`sprintf`/`scanf` patterns, `system`/`popen` with non-literal command, format-string misuse, hardcoded secrets.
  - Rules must be pattern-precise enough to keep false positives manageable; each rule is tested on at least one positive and one negative fixture.
- **Normalization:** one finding schema; severity mapping documented per tool; CWE from rule metadata or Bandit issue CWE where available (otherwise null, never invented).
- **Explanations:** `rules/explanations/` maps rule family/ID to title, CWE, why it matters, remediation and references. Every bundled rule has an entry. Unknown rules receive a generic template + original tool message. No LLM is called anywhere.
- **Evidence:** short matched source snippet (escaped in UI/report), never raw HTML.

### 4.6 Security and privacy checklist

- Never execute, compile or import uploaded code. Pass files to Bandit/Semgrep only.
- Zip extraction validates member count, uncompressed size, extensions, rejects absolute paths, `..`, symlinks and duplicate slip patterns; extract only regular files into a per-scan temp dir; delete temp dirs after scanning.
- All code/tool output is untrusted text; render with React escaping; report templates autoescape; strict CSP; no `dangerouslySetInnerHTML` on user data.
- Ownership enforced in one query helper used by every scan-scoped route; tests for cross-user 404s.
- Secrets only in environment variables / Space secrets; `.env.example` contains placeholders; `.gitignore` covers `.env`, caches, temp files, dataset downloads.
- Auth cookie `HttpOnly`, `SameSite=Lax`, `Secure` in production; no token in localStorage; login/scan endpoints have a small in-memory rate limit per IP.
- Scan creation body limit and tool timeouts; safe error messages that never leak secrets or stack traces.

---

## 5. CAG and GNN design (scoped to three weeks)

### 5.1 Fidelity statement

We implement a **CAG-inspired, statement-level** representation for C/C++ functions. All five paper relations are present: AST hierarchy, CFG, PDG (control + data), dominator tree and post-dominator tree. It is deliberately a structured-C subset, not a full C++ parser/semantic analyser. UI, report, model card and thesis call it "CAG-inspired (scoped subset)" and never claim exact paper reproduction.

**Why statement-level:** the paper's idea is to aggregate multiple program views into one graph. Making each statement/predicate the graph node (with its token text) keeps graphs small and readable, makes the five relation families tractable in Python, and makes the Graph Explorer useful. This is a documented design choice, not a hidden simplification.

### 5.2 Nodes and edges

**Nodes:** statements and control predicates inside one function definition, plus synthetic `ENTRY` and `EXIT`. Compound/block wrappers are flattened; no separate node for every expression token. Each node stores:

```text
id, kind (normalized statement type), text, tokens[<=10],
start_line, end_line, start_col, end_col, is_synthetic
```

Normalized node types (around 12–16): entry, exit, declaration, assignment, call, if, loop, switch, return, jump, block-other, expression-other. Tokens: identifiers/keywords/literals from the statement's source segment, comments stripped, capped at 10; string/number literals normalized to `<STR>`/`<NUM>` to reduce project-specific noise (documented).

**Typed directed edges:**

| Relation | Direction | Meaning |
|---|---|---|
| `ast` | parent controlling statement → directly nested statement | statement-level AST hierarchy |
| `cfg` | statement → next executable statement | includes branch edges with label `true`/`false`/`epsilon`, loop back-edges, return/break/continue to exit or loop target |
| `control` | controlling predicate → controlled statement | PDG control dependence from post-dominator frontier |
| `data` | definition statement → use statement | PDG data dependence via intraprocedural reaching definitions for local variables/parameters; label = variable name; pointer/field accesses approximated conservatively or omitted |
| `dom` | immediate dominator → node | dominator tree edge |
| `postdom` | immediate post-dominator → node | post-dominator tree edge |

`ENTRY`/`EXIT` participate in CFG, dominator and post-dominator computation; they remain in the stored graph as synthetic nodes. Graph metadata records CAG builder version, node/edge counts per relation, truncation/skip flags and unsupported constructs.

### 5.3 Eligibility and limits (C subset)

Parser: `tree-sitter-cpp` (parses both C and most C++), function definitions only. An eligible function must:

- parse as a complete function definition with a body;
- be no larger than **300 nodes** and **4,000 edges** after construction; larger functions are `skipped`;
- avoid unsupported constructs that would make CFG/PDG misleading: `goto`/labels, `setjmp`/`longjmp`, inline assembly, `try`/`catch`/`throw`, preprocessor conditionals inside the function body, lambdas/templates/complex C++ constructs. Function calls are opaque statements (not inlined). Globals/pointers/aliasing are not resolved; this is documented.

Supported control flow: sequence, `if/else`, `while`, `do-while`, `for`, `switch/case/default` (with fallthrough approximated), `break`, `continue`, `return`, nested blocks. Any function that fails construction is recorded with a diagnostic; it never fails the whole scan. Per-scan cap: 30 functions sent to GNN inference.

All of the above is frozen behind **Gate A** at the end of Week 1. If full PDG data edges are not reliable by then, drop `data` edges from the prototype graph (keep `control`) and clearly label the result "CAG-lite"; do not silently ship broken edges. The model and Graph Explorer still work with the remaining edge types.

### 5.4 Node features and model

To minimise dependencies and fit free CPU inference, we avoid gensim/Word2Vec and PyTorch Geometric:

- **Token encoding:** vocabulary built from the training split only (top ~5,000 tokens; `<PAD>`, `<UNK>`, `<STR>`, `<NUM>` specials). Each node's ≤10 tokens are mapped to IDs; a learnable `nn.Embedding` (dimension 32) is mean-pooled over non-pad tokens. This is a trained token embedding in place of pretrained Word2Vec — same role, simpler pipeline, documented deviation.
- **Node-type encoding:** learnable embedding (dimension 16) for normalized node type.
- **Input projection:** concatenate token mean + type embedding → linear layer → hidden dimension 64.
- **Message passing:** 2 layers of a relation-aware GIN-style layer in pure PyTorch. For each node, sum neighbour representations separately per edge type (6 types; use `index_add_` on edge lists), apply a per-relation linear map, sum with self representation, then MLP + LayerNorm + residual. Dropout 0.2. Sparse batched graphs can be concatenated with offset edge indices.
- **Attention pooling:** scalar attention score per node `e_i = w2^T tanh(W h_i + b)`, softmax to α_i, graph embedding = Σ α_i h_i. Store α_i as node attention weights for the UI.
- **Classifier:** small MLP → single logit → sigmoid probability.
- **Outputs:** `risk_probability` (0–1), `risk_band` using validation-calibrated thresholds (low/medium/high), top-attended nodes mapped to source lines, `model_version`.

Training/inference code lives in `ml/` and `app/analysis/ml/` as one shared model definition. No graph library beyond PyTorch is required at runtime.

### 5.5 Dataset, splits and evaluation

- **Primary dataset:** Devign/CodeXGLUE defect-detection dataset (C/C++ functions with binary labels), obtained from its public source after checking licence/access on Day 1. It is a security-related defect dataset, not a CWE-labelled vulnerability corpus; call results "security-defect risk", not CWE detection.
- **Fallback dataset:** SARD/Juliet C/C++ test suite (public NIST test cases) if Devign access/licence is a problem. Document that it is synthetic.
- **Preprocessing:** deduplicate exact/normalized functions; build CAG with the **production CAG module**; keep eligible graphs only; record counts at every stage (raw, deduped, eligible, skipped by construct/limit, label balance). Use up to 6,000 eligible functions for training/validation/test if available, balanced where sensible; exact numbers reported, never invented.
- **Leakage control:** split by function-group/project/commit where metadata allows; if the official split is not group-disjoint, build a grouped split and document the difference. Never train on test functions or tune thresholds on test.
- **Split:** grouped train/validation/test (approximately 70/15/15). Validation used for early stopping and threshold selection; test touched once for final metrics.
- **Baselines/ablations:** majority-class baseline; AST-only graph model (train with only `ast` edges); full CAG graph model. Optional if time: CAG without `dom`/`postdom`, and a second seed. Same architecture/splits/data for a fair comparison.
- **Metrics:** accuracy, precision, recall, F1, ROC-AUC, PR-AUC, confusion matrix, Brier/calibration summary on test. Report all real numbers and failure analysis. No target such as "79%" is promised. A modest but honest result plus a clean ablation is a valid outcome.
- **Training environment:** laptop CPU or free Colab CPU; small graphs (≤300 nodes), 2-layer 64-wide model trains in minutes per run. Seeds fixed; logs saved. Dataset raw files are not committed if large or licence-restricted; manifests/scripts and final metrics are.
- **Artifact (`ml/artifacts/cag-gnn-v1/`):** `model.pt`, `vocab.json`, `config.json`, `thresholds.json`, `metrics.json`, `model-card.json`, SHA256 manifest. Copied into the backend image; weights are small (well under a few MB).

### 5.6 Interpretation boundaries

- SAST findings = line-level rule evidence with possible false positives.
- CAG score = function-level risk signal; it does not identify a CWE or prove exploitability, and attention is model-internal importance, not a causal explanation.
- Low score ≠ safe; high score ≠ confirmed vulnerable; unsupported functions are skipped, not silently scored 0.
- These statements appear in the UI, every report, the model card and the thesis.

---

## 6. Frontend design

### 6.1 Routes

| Route | Screen |
|---|---|
| `/` | Landing: value proposition, three-layer pipeline (SAST → CAG GNN → report), sample finding preview, CTA |
| `/login`, `/register` | Auth forms with validation/error states |
| `/app` | Dashboard: summary stats, recent scans, new-scan CTA, history entry |
| `/app/scan/new` | Tabs: Paste / Upload files / Upload zip; limits and language hints; submit |
| `/app/scans/:id` | Scan workspace: status/progress, summary; Findings tab (code viewer + list/detail); Functions tab (risk cards/detail); Graph tab; Report tab; diagnostics |
| `/app/scans/:id/graph` | Deep-linkable Graph Explorer with function picker |
| `/methodology` | Public methodology + model card + limitations + citation |

History lives on the dashboard (with filters/search); separate `/app/history` page optional if needed. Account settings/password change are stretch.

### 6.2 Workspace behaviour

- Header: scan title, status pill, created time, engine/model version, actions (new scan, delete, report links).
- Summary strip: findings by severity, files scanned, functions scored/skipped, partial-scan warning.
- Desktop two-pane: left code/file viewer; right tabs for findings, functions, graph, report. On narrow screens stack with a sticky tab bar.
- Finding selection scrolls the code viewer to the line and highlights the span; source badge (Bandit/Semgrep), rule ID, CWE, severity, message, explanation, remediation.
- Function tab lists scored and skipped functions with reasons. Function detail shows probability/band, line span, top-attended nodes, graph stats, "Open in Graph Explorer".
- Report tab: preview HTML report or open printable version (`window.print()` with print CSS), download JSON/HTML.
- Partial/failed scans always show a visible diagnostics banner; never hide skipped functions or failed tools.

### 6.3 Graph Explorer specifics

- Cytoscape.js canvas; function selector; node count warning; layout options limited to fast presets (cose/grid/breadthfirst) and disabled for very large graphs (>800 nodes).
- Edge-type toggles for `ast`, `cfg`, `control`, `data`, `dom`, `postdom` with consistent colours + text labels; node-type legend.
- Attention highlight: node size/stroke or heat ring scaled by attention weight; button to focus top 10 attended nodes.
- Search/filter nodes by text; click node → inspector (type, tokens/text, line span, attention, incoming/outgoing edges by relation).
- Accessible fallback: toggle to a filterable node table and edge table; keyboard reachable controls. No graph canvas is the only way to access the data.

### 6.4 Visual direction

- Credible **security workbench**: quiet neutral surfaces, one restrained accent, strong monospace/code typography, compact tables, semantic severity colours used consistently across findings, function cards, graph and report.
- Landing page may be more expressive; app pages are dense, calm and task-focused.
- Light theme only (dark code viewer); skip theme switching. Ensure readable contrast, visible focus, labelled controls and reduced-motion friendliness for essential interactions.

---

## 7. Repository structure

```text
codeguardian-ai/
├─ frontend/
│  ├─ src/
│  │  ├─ app/                  # router, providers, shell
│  │  ├─ features/             # auth, dashboard, scan, results, functions, graph, report, methodology
│  │  ├─ components/           # small local UI primitives (no large component library required)
│  │  ├─ lib/                  # API client, query keys, formatters, severity/edge colours
│  │  └─ styles/
│  ├─ e2e/                     # Playwright main journey
│  ├─ package.json
│  └─ vite.config.ts
├─ backend/
│  ├─ app/
│  │  ├─ main.py               # FastAPI app, static SPA serving, startup/shutdown
│  │  ├─ api/v1/               # auth.py, scans.py, findings.py, functions.py, reports.py, analytics.py, meta.py, health.py
│  │  ├─ core/                 # config, security, logging, errors
│  │  ├─ db.py                 # engine, session helpers
│  │  ├─ models.py             # SQLAlchemy models
│  │  ├─ schemas.py            # Pydantic models
│  │  ├─ services/             # scan_service, report_service, analytics_service
│  │  ├─ worker/               # queue.py, tasks.py, run_scan.py
│  │  ├─ analysis/
│  │  │  ├─ sast/              # languages.py, archive.py, bandit_adapter.py, semgrep_adapter.py, normalize.py
│  │  │  ├─ cag/               # extract.py, cfg.py, dominators.py, pdg.py, aggregate.py, limits.py
│  │  │  └─ ml/                # model.py (shared with ml/), artifact.py, predict.py
│  │  └─ reports/              # json_report.py, html_report.py, templates/report.html.j2
│  ├─ rules/
│  │  ├─ semgrep/              # our YAML rules by language
│  │  ├─ explanations/         # rule/CWE explanation + remediation templates
│  │  └─ fixtures/             # vulnerable/safe samples for rule tests
│  ├─ alembic/
│  ├─ tests/
│  └─ pyproject.toml
├─ ml/
│  ├─ data/                    # download/prepare/split scripts, documentation, manifests
│  ├─ training/                # preprocess.py, train.py, evaluate.py, baselines.py
│  └─ artifacts/cag-gnn-v1/    # exported model + vocab + config + metrics + model card
├─ docker/
│  ├─ Dockerfile               # multi-stage: Node build → Python runtime, final SPA + API + worker
│  └─ entrypoint.sh            # migrate + start Uvicorn (single worker)
├─ docker-compose.yml          # local Postgres + backend (optional frontend dev service)
├─ .github/workflows/ci.yml    # optional if time: backend tests + frontend build
├─ docs/
│  ├─ architecture.md
│  ├─ cag-design.md
│  ├─ evaluation-report.md
│  ├─ model-card.md
│  └─ deploy-free.md           # exact HF Spaces + Neon setup, env vars, backup route
├─ README.md
└─ .env.example
```

**Key rule:** training data preparation imports the exact `app.analysis.cag` code used by the worker. No second graph builder in `ml/`.

---

## 8. Three-week prototype execution plan

This schedule delivers the **prototype core in Section 3.1** and treats Section 3.2 as optional. Assumption: about **30–35 focused hours per week (~95–105 hours total)**. If actual available time is lower, follow the cut list in Section 8.2 rather than slipping the Day 19 public smoke test. Days are work blocks, not necessarily calendar days.

### Week 1 — Working SAST website + CAG builder core

| Day | Work | Done when |
|---|---|---|
| 1 | Day-0 smoke tests: create GitHub, Neon, free container host accounts; deploy a hello-world React+FastAPI container with Neon connection; verify Bandit, Semgrep (inside Linux container), tree-sitter-cpp, CPU PyTorch; download dataset and confirm licence/access. Set up repo, `.env.example`, Dockerfile skeleton. | Public hello-world URL works against Neon; all core tools run in the container; dataset/licence decision recorded |
| 2 | Backend DB models + initial Alembic migration; auth register/login/logout/me with Argon2id + HttpOnly JWT cookie; frontend auth pages, protected routes, app shell. Auth/API tests. | Register/login/logout works locally; unauthorized routes redirect; ownership helper exists |
| 3 | Scan creation API (paste and file upload core; ZIP only if time), language detection, limits; DB records; in-process worker queue + startup stale-job cleanup; dashboard/history list API; frontend new-scan page + dashboard. | A submitted scan reaches `completed` with no engines yet; oversized/unsupported inputs rejected with clear errors |
| 4 | Bandit and Semgrep adapters (fixed args, temp dirs, timeout, JSON parsing), our JS/TS/C rule set, finding normalizer, explanation templates; integrate into worker; findings endpoint. | Fixture project produces normalized real findings with CWE/severity/explanation/remediation |
| 5 | Scan workspace UI: polling status/summary, findings list/filters, CodeMirror code viewer with line highlight, finding detail, diagnostics/partial banner. | Sample scan can be submitted and reviewed end-to-end in the browser |
| 6 | CAG part 1: tree-sitter function extraction, eligibility checks, statement nodes/tokens, AST hierarchy, CFG for structured constructs (if/else, loops, switch, break/continue/return), synthetic ENTRY/EXIT. | Builder produces valid CFG for straight-line, branch, loop and switch fixtures |
| 7 | CAG part 2: dominator/post-dominator trees, control-dependence PDG, lexical data-dependence approximation, edge aggregation, limits, JSON export; golden invariant tests. Deploy current SAST app to public URL. **Gate A.** | CAG golden tests pass; public SAST flow works. If PDG data is failing, invoke CAG-lite cut (Section 8.2) now |

### Week 2 — Dataset, model, function risk, Graph Explorer

| Day | Work | Done when |
|---|---|---|
| 8 | Dataset preprocessing: download/parse chosen dataset, dedupe, split groups, run production CAG builder, save graph dataset + split manifests + counts report. | Reproducible preprocessed graph dataset with documented counts and no train/test overlap |
| 9 | Shared PyTorch model, training loop, evaluation script; token vocab from train only; train full-CAG model; save metrics and artifact skeleton. | First measured test metrics + confusion matrix exist; inference loads artifact |
| 10 | Majority baseline; validation threshold selection; model card; final artifact export with manifest. AST-only ablation only if time (Section 3.2). | Evaluation report has real metrics for the full CAG model and majority baseline; artifact included in image |
| 11 | Worker integration of CAG + batched GNN inference; store function analyses/top nodes; functions API; function list/detail UI showing score, band, skipped reasons, top-attended lines. | C/C++ sample scan shows function risk cards and diagnostics; missing-artifact path tested |
| 12 | Graph Explorer: Cytoscape view, edge-type toggles, attention highlight, node inspector, top-attended focus; node search and table fallback only if time. | Stored CAG opens in Explorer; filters and inspector work |
| 13 | End-to-end integration: run paste and file-upload scans with a mixed sample project, fix integration bugs, verify report endpoints, redeploy public container with model artifact. | Public URL supports full SAST + CAG function-risk + graph for sample project |
| 14 | Buffer/catch-up + midpoint review. Run tests, clear critical bugs, record what remains. **Gate B.** | Local and public demo path works; any CAG-lite/model decisions documented |

### Week 3 — Reports, analytics, hardening, public release

| Day | Work | Done when |
|---|---|---|
| 15 | JSON + printable HTML report builders and templates; report tab/buttons; print CSS; methodology/model-card page. | Report downloads match UI; print preview looks correct and includes limitations/model version |
| 16 | Analytics summary endpoint + dashboard cards; history filters/delete; landing page; empty/loading/error/404 states. | Dashboard shows real user-scoped counts and recent scans; delete cascades |
| 17 | High-value tests: backend auth/ownership/zip/limits/normalizer/CAG goldens/worker partial failure; one Playwright main journey; fix failures. | Pytest suite + Playwright journey pass locally |
| 18 | Security + UX pass: cross-user tests, CSP/escaping, cookie flags, body/timeouts, keyboard/focus/table fallback, responsive width checks; seed demo account/sample data script. | Checklist verified; demo account can show a completed multi-language scan |
| 19 | Final public deploy from clean commit; run Playwright smoke against public URL; verify cold start, model loaded, DB migration, sample scan, report download. Record backup demo video/screenshots. | Public URL passes smoke test; README has run/deploy steps; video backup recorded |
| 20 | Freeze features; fix only release-blocking bugs; finalize docs (architecture, CAG design, evaluation report, model card, deploy-free, limitations). | Docs complete; `main` matches deployed build; no secrets committed |
| 21 | Final buffer / submission check; tag release; verify repo clean and public URL live. | Release tagged; submission checklist complete |

### 8.1 Gates

- **Gate 0 (Day 1):** free public deploy + Neon + all core tools work; otherwise switch host/tool immediately.
- **Gate A (Day 7):** CAG golden tests pass. Fallback: CAG-lite (AST + CFG + dominator/post-dominator + control dependences; data edges dropped and documented). Do not spend Week 2 debugging the graph builder.
- **Gate B (Day 14):** full public vertical slice works (SAST + GNN function risk + Graph Explorer). If the model is weak, report it honestly; do not block reports/deploy.
- **Gate C (Day 19):** public E2E smoke passes. After Day 19, no new features.

### 8.2 If time slips — cut in this order

1. Ablations beyond the majority baseline (AST-only is the first optional item).
2. ZIP upload (keep paste + individual files).
3. Interactive analytics cards and history filters (keep simple counts and the scan list).
4. Graph Explorer search/table fallback (keep the core canvas, filters and inspector).
5. Semgrep rules beyond 8–10 high-confidence rules (keep at least JS + C coverage).
6. Landing page polish and separate methodology page styling (methodology content must remain visible somewhere).
7. Data edges if Gate A is at risk (CAG-lite).
8. Server HTML report preview (keep JSON + print HTML) only as a last resort.

**Never cut:** real Bandit/Semgrep processing, at least one CAG + GNN function risk with graph view, JSON/print report, ownership checks, public deployment, model card/limitations.

### 8.3 Stretch only if the prototype core is green before Day 19

- ReportLab server PDF (pure Python, free).
- AST-only vs full-CAG ablation if not already done.
- CAG adaptation for Python (otherwise a future-work note in the full project).
- GitHub public ZIP import, extra rules, account settings.

---

## 9. Verification and evaluation strategy

### 9.1 Backend unit/integration tests (pytest)

- Auth: register/login/logout, bad credentials, cookie flags, protected routes.
- Ownership: user B gets 404 for user A's scan, findings, functions, graph and report.
- Uploads: allowed extensions, size/count limits, unsupported/binary handling; if ZIP upload is included, zip-slip/absolute-path/symlink rejection.
- SAST: Bandit fixture output normalization; Semgrep fixture output normalization; every bundled rule has one positive and one negative fixture; explanation template exists for every rule.
- CAG golden fixtures: straight-line, if/else, nested if, while, for, switch with break, early return, simple data dependency, pointer/array case. Assert CFG successors, idom/ipdom trees, control/data edges, edge counts by relation, node/edge caps, no duplicate edges, and skip diagnostics for unsupported constructs.
- Worker: happy path fixture scan; timeout/tool failure; missing model artifact; function over node cap; stale running scan recovery. Verify terminal status and diagnostics.
- Model/inference: deterministic preprocessing and fixed-seed inference within tolerance; artifact manifest check.

### 9.2 ML evaluation

- Saved split manifests and count tables (raw → deduped → eligible → skipped → final; label balance per split).
- Metrics on held-out test: accuracy, precision, recall, F1, ROC-AUC, PR-AUC, confusion matrix, Brier; validation-selected threshold; same data for majority and AST-only baseline.
- Error analysis: inspect examples of false positives/negatives and list likely causes (dataset label noise, unsupported patterns, class imbalance).
- No test-set tuning and no invented numbers. If metrics are modest, state it and discuss why the graph signal/limited data limits performance.

### 9.3 Frontend and E2E

- Minimal Vitest/Testing Library tests for finding filters, function list statuses and graph table fallback if time permits.
- One Playwright main journey: register/login → new scan (paste sample) → wait for completed → select finding and see code line highlight → open Functions → open Graph Explorer → toggle an edge type → open node inspector → download JSON report/open print HTML → dashboard/history shows scan → delete scan → logout.
- Additional checks: unauthenticated redirect, unsupported/oversized input error, second-user access isolation (API test covers this primarily).
- Responsive spot-check at mobile/tablet/desktop widths; keyboard-only pass through login, new scan, finding selection, tabs and graph filters/table.

### 9.4 Deployment and performance checks

- Measure one mixed fixture scan (small Python + JS + C files): API response time, scan duration, largest graph size, peak memory on the free instance.
- Verify migrations run on container start, health endpoint reports DB/model/tools, cold start after sleep, and no secrets appear in client bundle/logs.
- Confirm the public URL uses HTTPS; cookies are `Secure`, `HttpOnly`, `SameSite=Lax`; CSP header present.

---

## 10. Risks and mitigations

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| C CFG/PDG construction overruns 3-week plan | High | High | Statement-level CAG, structured subset, ~300-node cap, golden fixtures, Gate A at Day 7; CAG-lite fallback |
| Free host/DB asks for card or changes limits | Medium | High | Day-1 deploy smoke test; provider-neutral Docker image; document a backup host/tunnel path; never enter payment details |
| Free container sleeps/cold starts or loses in-memory job | Medium | Medium | Warn in UI ("warm before viva"); startup marks stale scans failed; keep scans short; no reliance on persistent local disk |
| Dataset unavailable or licence unclear | Medium | High | Check Day 1; fallback to public SARD/Juliet C functions; document source, licence and synthetic nature |
| Dataset label noise / modest metrics | High | Medium | Grouped splits, dedupe, honest metrics + limitations; product relies on SAST + risk signal together; no promised accuracy |
| Semgrep on Windows local dev is awkward | Medium | Low | Develop backend in Docker/WSL (Linux); Semgrep runs there and in deployment; fallback develop with Bandit-first then verify Semgrep in container |
| 3-week scope overload | High | High | Daily done criteria; Gate B mid-point; ordered cut list; no LLM/GitHub/CodeBERT or extra infrastructure |
| Graph JSON bloats DB/API | Low | Medium | Node/edge caps, fetch graph only on demand, compact fields, no graphs in report JSON |
| Security bug (zip slip, cross-user access, XSS) | Medium | High | Central ownership helper + tests; zip validation tests; React escaping + CSP; no code execution; report autoescape |
| Model artifact missing/corrupt in deploy | Low | Medium | Health check + startup logging; per-scan diagnostic `MODEL_UNAVAILABLE`; artifact copied during Docker build with small size |
| Time lost on visual polish | Medium | Medium | Use one clean workbench style; finish functional pages before styling; landing page last |

---

## 11. Decisions made and remaining assumptions

### Decisions made (v0.4)

- **Milestone:** the next three weeks produce a **prototype** for demonstration; the full project continues after review (Section 3.6). Core demo scope is separated from nice-to-have items.
- **Paper link:** C/C++ statement-level CAG-inspired graph with AST, CFG, PDG (control + data), dominator and post-dominator edges; pure-PyTorch relation-aware GIN-style GNN with attention pooling; Devign/CodeXGLUE dataset primary, SARD/Juliet fallback. C/C++ confirmed by the user.
- **Product breadth:** Bandit for Python; Semgrep OSS + original local YAML rules for JS/TS and C/C++; deterministic explanations only.
- **Zero-cost stack:** React SPA served by FastAPI from one Docker container on a free host; Neon free PostgreSQL; in-process worker thread instead of Redis/Celery; PyTorch CPU; browser print-to-PDF instead of WeasyPrint.
- **Deferred beyond the prototype:** LLM explanations, CodeBERT, GitHub import/OAuth, refresh tokens/password reset, Celery/Redis, separate hosting, server-side PDF generation, non-C CAG languages, extra ablations, ZIP (if time), analytics extras.

### Answered question and remaining assumption

- **Available time (answered):** the user will manage the time and asked not to block on a weekly-hours estimate. The schedule assumes roughly 30–35 focused hours per week (~95–105 hours over three weeks); if actual time is lower, the cut list in Section 8.2 applies from Day 1 (drop zip upload, extra ablations, table fallback and most polish; keep the core flow, one model comparison, the report and deployment).
- **Free-tier availability** cannot be guaranteed from the plan alone; Day 1 smoke tests settle the host/DB and dataset choices before feature work. Never add a paid plan if a free tier is temporarily unavailable — use the documented free fallback or defer the affected step.

---

## 12. Next step

1. Switch out of Plan mode and confirm the parallel build approach (`codeguardian-ai-component-workstreams.md`): run **W0 alone first** to create the repo, freeze contracts and placeholders and tag `foundation-v0`.
2. After W0 is merged, launch Wave 1 chats in separate worktrees (W1, W2, W4, W5, W8), merge them in the documented order, then Wave 2 (W6, W3, W7, W9, W10, W11), then W12 integration and release.
3. Execute the Day 1 free-tier smoke tests (GitHub, Hugging Face CPU Space, Neon free Postgres, Bandit/Semgrep availability, dataset source/licence) before building feature work, and record the results in the W1/W6 handoffs.

**Status:** v0.4 plan and the v1.0 component workstreams document are ready for implementation; no code has been written yet. Implementation starts only after the user switches agents out of Plan mode.

