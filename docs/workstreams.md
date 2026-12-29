# CodeGuardian AI — Component Workstreams & Integration Plan

**Version:** v1.1 – W12 integration edition (2026-12-29). Change note: CCR dispositions and integration decisions (W2 405 code, optional test-only `TEST_DATABASE_URL`, W4 empty-input `run_sast`, W5 builder version, deferred W9 deep-link/filter requests, Docker Spaces cost caveat, W6 model-quality disclosure) are recorded in `docs/contracts/DECISIONS.md`; no endpoint, field, enum, table or manifest changed, and the frozen-path diff since `foundation-v0` is empty. W12 also records the free-CI workflow, Playwright E2E suite, bundle-split note and honest deployment limits.
**Date:** 27 December 2026 (v1.0); 29 December 2026 (v1.1)
**Companion plan:** `codeguardian-ai-cag-plan.md` (v0.4 – three-week prototype, zero budget).

**What this document is for:** the companion plan defines *what* the prototype is and why. This document splits it into **13 workstreams (W0–W12)** that can each be given to a separate chat, built in a separate git worktree, and merged without one chat rewriting another chat's files. W0 lays the foundation and freezes the contracts; W1–W11 build the components in parallel; W12 is the final integration, end-to-end test and release chat.

**If the two documents disagree:** this document governs interfaces, JSON shapes, file ownership and merge order. The v0.4 plan governs product scope, the CAG/GNN design and the three-week milestone. The zero-budget rule and the "prototype, not final project" rule from v0.4 always apply.

---

## Part 1 — How to use this document

### 1.1 Workstreams at a glance

| ID | Workstream | Main outcome | Starts in | Depends on |
|---|---|---|---|---|
| **W0** | Foundation, Contracts & Repo Skeleton | Frozen contracts, repo skeleton, DB models + initial migration, shared schemas/types, fixtures, compiling placeholders | Step 0 (alone) | — |
| **W1** | Infrastructure & Free Deployment | Multi-stage Dockerfile, Compose, entrypoint, health endpoint, HF Space + Neon smoke test, deploy runbook | Wave 1 | W0 |
| **W2** | Backend Platform, Auth & Ownership | App factory, config, security, error handling, rate limiting, auth API, ownership helper, test fixtures | Wave 1 | W0 |
| **W3** | Scan Intake, Queue & Worker | Scan create/list/detail/delete APIs, input validation, in-process queue/worker, pipeline orchestration, summaries, diagnostics | Wave 2 | W0, W2, W4, W5 (W6 for real scoring) |
| **W4** | SAST Engines, Rules & Explanations | Bandit adapter, Semgrep adapter, original YAML rules, finding normalizer, deterministic explanation templates, fixtures | Wave 1 | W0 |
| **W5** | CAG Builder | tree-sitter extraction, statement nodes, AST/CFG/PDG/dominator/post-dominator edges, graph JSON, golden tests | Wave 1 | W0 |
| **W6** | ML Dataset, Training & Inference | Dataset preparation, pure-PyTorch model, training/evaluation, model artifact, model card, inference scorer | Wave 2 | W0, W5 |
| **W7** | Results, Reports, Analytics & Meta API | Findings/functions/graph/report/analytics/meta endpoints, JSON + printable HTML reports, services | Wave 2 | W0, W2 |
| **W8** | Frontend Foundation, Auth & Landing | Vite/React/TS setup, router, API client, design tokens/primitives, app shell, landing, auth pages, protected routes | Wave 1 | W0 |
| **W9** | Dashboard, Scan Intake & Workspace UI | Dashboard/history, new-scan page, scan workspace, findings list/detail, CodeMirror viewer, Functions tab | Wave 2 | W0, W8 (APIs mocked until merged) |
| **W10** | Graph Explorer UI | Cytoscape canvas, function picker, edge filters, attention focus, node inspector, table fallback | Wave 2 | W0, W8 |
| **W11** | Reports & Methodology UI | Report tab, JSON/HTML download, print flow, public Methodology/Model-card page | Wave 2 | W0, W8 |
| **W12** | Integration, E2E, Security QA & Release | Merge order, contract-change application, cross-component fixes, Playwright journey, public smoke, docs, release tag | Wave 3 | All |

### 1.2 Rules of engagement (give these to every workstream chat)

1. **One chat = one workstream = one git worktree + one branch.** Never run two workstreams in the same working directory.
2. **Stay inside your owned paths.** Files outside them are read-only inputs. Do not "quickly fix" another workstream's file; record the issue in your handoff instead.
3. **Never edit frozen contracts directly:** `docs/contracts/**`, `backend/app/schemas/**`, `backend/app/models.py`, `backend/alembic/**`, `frontend/src/lib/api/types.ts`, `backend/pyproject.toml`, `backend/requirements-tools.txt`, `frontend/package.json` (all created by W0). Need a change or a new package? Add a **Contract change request** to `docs/handoffs/W<n>.md` and code against the current contract/manifests. Only W0 and W12 edit these files.
4. **Build against stubs and mocks, not against another chat's branch.** The W0 skeleton compiles and runs; replace your placeholder modules with real implementations.
5. **No new paid dependency, external API, LLM call, Redis, Celery, second container, or dataset that needs payment.** Work with the packages W0 already declared (v0.4 lists the stack). If something is genuinely missing, do not install it into the shared manifests — write a contract change request naming the exact package and version so W12 can add it consistently.
6. **Do not weaken tests or acceptance criteria to make them pass.** Report anything unfinished honestly.
7. **Finish with a clean commit on your branch and `docs/handoffs/W<n>.md`.** Do not merge or push to `main` unless you are the coordinating chat/W12.
8. **Security basics always apply:** never execute or compile submitted code; treat all code, filenames and tool output as untrusted text; no secrets in git; no `dangerouslySetInnerHTML` on user data.

### 1.3 Kickoff prompt for a workstream chat

Copy this, fill the two placeholders, and paste it with the workstream section from Part 3 (or tell the agent to read that section):

```text
You are the implementer for CodeGuardian AI workstream W<number> (<name>).

Read first:
1. docs/workstreams.md — especially Part 2 (frozen contracts) and the section for W<number>.
2. docs/contracts/ — all files relevant to your workstream.
3. docs/handoffs/W0.md and any handoffs from the workstreams you depend on.

Work only in git worktree <path> on branch <ws/branch-name>. You own only the paths listed
for W<number>. Everything else is read-only input. Do not edit contracts, schemas, models,
package manifests or another workstream's files. If the contract is insufficient, add a
"Contract change request" to your handoff instead of changing the contract.

Deliver the tasks and acceptance criteria in the W<number> section. Write focused tests for
your own code, run them, and commit your work on your branch. Finish by writing
docs/handoffs/W<number>.md using the template in Part 5.4 (what was built, files, commands
run and results, contract change requests, unresolved issues, merge notes).

Do not start work assigned to another workstream. Do not use paid services. Do not claim
something works unless you ran it and saw the result.
```

### 1.4 Recommended execution waves

| Wave | Workstreams run in parallel | Gate before next wave |
|---|---|---|
| **Step 0** | W0 alone on `main` (or `ws/w0-foundation` merged to `main`) | `main` has frozen contracts; backend tests (skeleton) pass; frontend build passes |
| **Wave 1** | W1, W2, W4, W5, W8 | Branches merged to `main` in order W2 → W4 → W5 → W8 → W1; backend + frontend tests pass; W0 contract unchanged |
| **Wave 2** | W3, W6, W7, W9, W10, W11 | Branches merged in order W6 → W3 → W7 → W9 → W10 → W11; backend tests pass; frontend build passes |
| **Wave 3** | W12 (single integration chat) | Public URL passes the smoke journey; release tagged |

Wave 2 workstreams branch from `main` **after all Wave 1 branches have been merged**, so they see the real auth helper, SAST/CAG facades and frontend shell. Dependencies inside a wave are handled with mocks or interfaces: W3 codes against W4/W5 (already merged) and handles a missing ML artifact; W9/W10/W11 use the frozen TS types and local mock data until W3/W7 are merged.

---

## Part 2 — Frozen shared contracts

Everything in this part is created by **W0** as code, types and short contract documents under `docs/contracts/`. After W0 is merged, these files are frozen for all other workstreams. W12 is the only chat allowed to change them.

### 2.1 File ownership map

| Owner | Owned paths (write access) |
|---|---|
| **W0** (foundation, then frozen) | `docs/contracts/**`, `docs/workstreams.md`, `docs/product-plan.md`, `docs/handoffs/W0.md`, `.gitignore`, `.env.example`, root `README.md` (stub until W12), `backend/pyproject.toml`, `backend/requirements-tools.txt`, `backend/alembic.ini`, `backend/alembic/**`, `backend/app/models.py`, `backend/app/schemas/**`, `backend/tests/smoke/**`, `frontend/package.json`, `frontend/package-lock.json`, `frontend/src/lib/api/types.ts`, `fixtures/**`. W0 also creates every placeholder file listed below; ownership transfers after its handoff. |
| **W1** | `docker/**`, `docker-compose.yml`, `.dockerignore`, `backend/app/api/v1/health.py`, `backend/app/services/health_service.py`, `backend/tests/infra/**`, `docs/deploy-free.md`, `docs/handoffs/W1.md` |
| **W2** | `backend/app/main.py`, `backend/app/core/**`, `backend/app/db.py`, `backend/app/api/deps.py`, `backend/app/api/v1/auth.py`, `backend/app/services/auth_service.py`, `backend/app/services/ownership.py`, `backend/scripts/seed_demo.py`, `backend/tests/conftest.py`, `backend/tests/auth/**`, `backend/tests/ownership/**`, `backend/tests/platform/**`, `docs/handoffs/W2.md` |
| **W3** | `backend/app/api/v1/scans.py`, `backend/app/services/scan_service.py`, `backend/app/services/scan_validation.py`, `backend/app/services/summary_service.py`, `backend/app/worker/**`, `backend/tests/scans/**`, `backend/tests/worker/**`, `docs/handoffs/W3.md` |
| **W4** | `backend/app/analysis/sast/**`, `backend/rules/semgrep/**`, `backend/rules/explanations/**`, `backend/rules/fixtures/**`, `backend/tests/sast/**`, `docs/sast-rules.md`, `docs/handoffs/W4.md` |
| **W5** | `backend/app/analysis/cag/**`, `backend/tests/cag/**`, `docs/cag-design.md`, `docs/handoffs/W5.md` |
| **W6** | `ml/**`, `backend/app/analysis/ml/**`, `backend/tests/ml/**`, `docs/evaluation-report.md`, `docs/model-card.md`, `docs/handoffs/W6.md` |
| **W7** | `backend/app/api/v1/{findings,functions,reports,analytics,meta}.py`, `backend/app/services/{findings_service,functions_service,report_service,analytics_service,meta_service}.py`, `backend/app/reports/**`, `backend/tests/results/**`, `backend/tests/reports/**`, `docs/handoffs/W7.md` |
| **W8** | `frontend/src/main.tsx`, `frontend/src/app/**`, `frontend/src/lib/**` (except frozen `types.ts`), `frontend/src/components/**`, `frontend/src/styles/**`, `frontend/src/features/auth/**`, `frontend/src/features/landing/**`, `frontend/vite.config.ts`, `frontend/tsconfig*.json`, `frontend/index.html`, `frontend/src/test/**`, `docs/handoffs/W8.md` |
| **W9** | `frontend/src/features/dashboard/**`, `frontend/src/features/scan-intake/**`, `frontend/src/features/workspace/**`, `frontend/src/features/findings/**`, `frontend/src/features/functions/**`, `docs/handoffs/W9.md` |
| **W10** | `frontend/src/features/graph/**`, `docs/handoffs/W10.md` |
| **W11** | `frontend/src/features/report/**`, `frontend/src/features/methodology/**`, `docs/handoffs/W11.md` |
| **W12** | Everything, for integration only: `e2e/**`, `docs/architecture.md`, `docs/demo-script.md`, `docs/handoffs/W12.md`, `README.md`, `.github/workflows/ci.yml`, `scripts/**`, contract changes. |

**Rules for the map:** a path has exactly one owner after W0. Test files belong to the workstream that owns the code under test; shared fixtures live in the owner's test folder or `backend/tests/conftest.py` (W2). W0 pre-creates placeholder files in all these paths so the skeleton imports and compiles; each owner replaces the placeholders in its own paths. `backend/app/api/v1/__init__.py` and `backend/app/api/v1/router.py` (if any) are W0-frozen; W2's `main.py` imports each module's `router` directly.

### 2.2 Cross-cutting conventions

- **Base URL:** `/api/v1`. JSON in UTF-8. IDs are UUID strings. Timestamps are ISO-8601 UTC with `Z`. Field names are `snake_case` in JSON and TypeScript.
- **Error envelope (every non-2xx JSON response):**
  ```json
  { "error": { "code": "VALIDATION_ERROR", "message": "Human readable", "details": {} } }
  ```
  `details` is an object or `null`. Stable codes: `VALIDATION_ERROR` (422), `UNAUTHENTICATED` (401), `INVALID_CREDENTIALS` (401), `EMAIL_TAKEN` (409), `FORBIDDEN` (403, unused by ownership checks), `NOT_FOUND` (404), `RATE_LIMITED` (429), `CONFLICT` (409), `SCAN_NOT_READY` (409), `PAYLOAD_TOO_LARGE` (413), `TOO_MANY_FILES` (422), `UNSUPPORTED_FILE` (422), `BINARY_FILE` (422), `NO_SUPPORTED_FILES` (422), `EMPTY_SCAN` (422), `DUPLICATE_FILENAME` (422), `ZIP_UNSAFE` (422), `ZIP_UNSUPPORTED` (422, if ZIP not implemented), `INTERNAL_ERROR` (500). Diagnostics use their own codes listed in 2.4.
- **Ownership:** every scan-scoped route resolves the scan with `user_id = current_user.id`. Missing and not-owned both return **404 `NOT_FOUND`**. W2 exposes `get_owned_scan(db, scan_id, user) -> Scan` in `app/services/ownership.py`; W3/W7 use it and never re-implement ownership checks.
- **Auth cookie:** name `cg_session`; JWT HS256 with claims `sub` (user UUID), `iat`, `exp`; lifetime `SESSION_TTL_HOURS` (default 168). Cookie flags: `HttpOnly`, `SameSite=Lax`, `Path=/`, `Secure` when `COOKIE_SECURE=true` (`ENV=production`). No tokens in response bodies or localStorage. Passwords hashed with Argon2id (`argon2-cffi`). Minimum password length 8, maximum 128. Email trimmed and lower-cased. Register logs the user in by setting the cookie.
- **Pagination:** list endpoints accept `limit` (default 20, max 100) and `offset` (default 0) where noted and return `{ "items": [...], "total": n, "limit": n, "offset": n }`.
- **Rate limiting:** in-memory per-IP sliding window for `/auth/login`, `/auth/register` and `POST /scans` (for example 20 requests per 5 minutes); return `429 RATE_LIMITED`. Tests must be able to disable or reset it via settings.
- **Logging:** structured lines with request id; never log passwords, cookies, tokens, full source contents or secrets. Stack traces only server-side.
- **Enums (identical in SQLAlchemy, Pydantic, TypeScript):**
  - `Severity`: `critical | high | medium | low | info`
  - `Confidence`: `high | medium | low`
  - `ScanStatus`: `queued | running | completed | partial | failed`
  - `SourceKind`: `paste | files | zip`
  - `ScanStage`: `queued | detecting | sast | cag | scoring | summarizing | done | failed`
  - `FindingSource`: `bandit | semgrep`
  - `FunctionStatus`: `scored | skipped | failed`
  - `RiskBand`: `low | medium | high`
  - `GraphMode`: `full | lite`
  - `NodeKind`: `entry | exit | declaration | assignment | call | if | loop | switch | return | jump | block-other | expression-other`
  - `EdgeType`: `ast | cfg | control | data | dom | postdom`
  - `Language`: `python | javascript | typescript | c | cpp` (files with `.h` are `c`; `.hpp` is `cpp`; JSX → `javascript`; TSX → `typescript`)

### 2.3 API contract (v1)

All routes are under `/api/v1`. "Auth" means a valid `cg_session` cookie; otherwise `401 UNAUTHENTICATED`. Resource routes return `404 NOT_FOUND` when the resource does not exist or belongs to another user. The canonical TypeScript types live in `frontend/src/lib/api/types.ts`; Pydantic models live in `backend/app/schemas/`.

#### Auth — owner W2

| Method | Path | Auth | Request | Success |
|---|---|---|---|---|
| POST | `/auth/register` | No | `RegisterRequest` | `201 User` + sets cookie |
| POST | `/auth/login` | No | `LoginRequest` | `200 User` + sets cookie |
| POST | `/auth/logout` | Yes | — | `204`, clears cookie |
| GET | `/auth/me` | Yes | — | `200 User` |

```ts
type User = { id: string; email: string; display_name: string | null; created_at: string };
type RegisterRequest = { email: string; password: string; display_name?: string | null };
type LoginRequest = { email: string; password: string };
```

#### Scans — owner W3

`POST /scans` accepts **`multipart/form-data` only** (one parser path; the frontend builds `FormData`):

- `mode=paste`: fields `filename` and `content`. One file. Empty content → `422 EMPTY_SCAN`.
- `mode=files`: repeated `files` parts. 1–20 files, total decoded text ≤ 1,048,576 bytes. Filenames must be base names (no path separators); duplicates → `422 DUPLICATE_FILENAME`. Over limits → `413 PAYLOAD_TOO_LARGE` or `422 TOO_MANY_FILES`.
- `mode=zip`: reserved, optional nice-to-have. If not implemented, return `422 ZIP_UNSUPPORTED`. The prototype UI hides ZIP by default.

Accepted extensions: `.py → python`; `.js/.jsx → javascript`; `.ts/.tsx → typescript`; `.c/.h → c`; `.cpp/.cc/.cxx/.hpp → cpp`. Unsupported extensions and binary/undecodable files are skipped with diagnostics (`UNSUPPORTED_FILE`, `BINARY_FILE`) if at least one valid file remains; otherwise the request fails with `422 UNSUPPORTED_FILE` or `422 BINARY_FILE`. File contents are decoded as UTF-8 with `errors="replace"` only after rejecting NUL bytes.

Success: **`202 Accepted`** with `ScanAccepted` and `Location: /api/v1/scans/{id}`. The scan is committed and enqueued before returning.

| Method | Path | Auth | Query / body | Success |
|---|---|---|---|---|
| GET | `/scans` | Yes | `status?`, `language?`, `limit`, `offset`; newest first | `200 Page<ScanListItem>` |
| GET | `/scans/{id}` | Yes | — | `200 ScanDetail` |
| DELETE | `/scans/{id}` | Yes | — | `204`; cascades files, findings, functions |
| GET | `/scans/{id}/files` | Yes | — | `200 { items: ScanFile[] }` (with contents, for the code viewer) |

```ts
interface Page<T> { items: T[]; total: number; limit: number; offset: number }
type Diagnostic = {
  code: string; severity: "info" | "warning" | "error"; stage: ScanStage;
  message: string; file_id?: string | null; filename?: string | null;
  function_name?: string | null; details?: Record<string, unknown> | null;
};
type ScanSummary = {
  files_total: number; files_scanned: number; files_skipped: number;
  findings_total: number;
  findings_by_severity: Record<Severity, number>;   // all five keys, zero-filled
  findings_by_source: Record<FindingSource, number>; // both keys
  findings_by_language: Partial<Record<Language, number>>;
  top_cwes: { cwe: string; count: number }[];
  functions_total: number; functions_scored: number; functions_skipped: number; functions_failed: number;
  functions_by_band: Record<RiskBand, number>;
  findings_capped: boolean;
  graph_mode: GraphMode;
  diagnostics: Diagnostic[];
};
type ScanListItem = {
  id: string; status: ScanStatus; stage: ScanStage; progress: number; source_kind: SourceKind;
  created_at: string; started_at: string | null; completed_at: string | null;
  error_message: string | null; summary: ScanSummary;
};
type ScanFileInfo = { id: string; filename: string; language: Language; size_bytes: number; sha256: string };
type ScanDetail = ScanListItem & {
  engine_version: string; model_version: string | null;
  files: ScanFileInfo[];
};
type ScanFile = ScanFileInfo & { content: string; diagnostics: Diagnostic[] };
type ScanAccepted = { id: string; status: "queued"; created_at: string };
```

`progress` is an integer 0–100; `stage` moves through `queued → detecting → sast → cag → scoring → summarizing → done` (or `failed`). Coarse progress: 5 at start, 20 after detection, 50 after SAST, 70 after CAG, 90 after scoring, 100 terminal. Polling interval is 2 seconds. Terminal statuses are `completed`, `partial`, `failed`. `summary` is always present (zero-filled before completion) and is rewritten at terminal status. `error_message` is a short user-safe message only for `failed`; all detailed reasons live in `summary.diagnostics`.

**Terminal status rule (owned by W3):** `failed` only when no analysis layer produced usable output (no SAST tool completed and no CAG graph was built/scored), or an unhandled worker exception occurred before any output. `partial` when at least one usable output exists and there is at least one warning/error diagnostic, skipped/failed file or function, capped findings, or unavailable model. `completed` when all requested layers ran with no diagnostics of severity `warning`/`error`. Zero findings from a tool that ran successfully is still `completed`.

#### Results — owner W7

| Method | Path | Auth | Query | Success |
|---|---|---|---|---|
| GET | `/scans/{id}/findings` | Yes | `severity?`, `source?`, `language?`, `cwe?`, `file_id?`, `limit`, `offset` | `200 Page<Finding>` |
| GET | `/scans/{id}/functions` | Yes | — | `200 { items: FunctionSummary[]; total: number }` |
| GET | `/scans/{id}/functions/{fid}/graph` | Yes | — | `200 FunctionGraph` |
| GET | `/scans/{id}/report` | Yes | `format=json` (default) or `format=html` | `200` JSON or HTML report |
| GET | `/analytics/summary` | Yes | — | `200 AnalyticsSummary` |
| GET | `/meta/model-card` | No | — | `200 ModelCardResponse` |

`findings` are ordered by severity (critical → info), then `start_line` ascending, then filename. `/functions` returns all functions ordered by `start_line`, then filename; it never includes graph JSON. `/report` returns `409 SCAN_NOT_READY` while the scan is `queued`/`running`; JSON is `Content-Disposition: attachment; filename="codeguardian-scan-{id}.json"`; HTML is `inline` with `text/html; charset=utf-8`.

```ts
type Finding = {
  id: string; scan_id: string; file_id: string; filename: string; language: Language;
  source: FindingSource; rule_id: string; title: string; message: string;
  explanation: string; remediation: string; cwe: string | null;
  severity: Severity; confidence: Confidence | null;
  start_line: number | null; end_line: number | null; start_col: number | null; end_col: number | null;
  evidence: string | null; metadata: Record<string, unknown>;
};
type TopNode = { node_id: string; attention: number; kind: NodeKind; text: string; start_line: number | null; end_line: number | null };
type FunctionSummary = {
  id: string; scan_id: string; file_id: string; filename: string; function_name: string;
  start_line: number; end_line: number; status: FunctionStatus;
  risk_probability: number | null; risk_band: RiskBand | null;
  top_nodes: TopNode[]; diagnostics: Diagnostic[]; model_version: string | null;
};
type CagNode = {
  id: string; kind: NodeKind; text: string; tokens: string[];
  start_line: number | null; end_line: number | null; start_col: number | null; end_col: number | null;
  is_synthetic: boolean; attention?: number | null;
};
type CagEdge = { source: string; target: string; type: EdgeType; label?: string | null };
type CagGraph = {
  schema_version: "cag-json-1"; mode: GraphMode; builder_version: string;
  nodes: CagNode[]; edges: CagEdge[];
  stats: { node_count: number; total_edges: number; edge_counts: Record<EdgeType, number> };
  warnings: { code: string; message: string }[];
};
type FunctionGraph = { function: FunctionSummary; graph: CagGraph | null };
type AnalyticsSummary = {
  scans_total: number; scans_completed: number; scans_partial: number; scans_failed: number; scans_in_progress: number;
  findings_total: number; findings_by_severity: Record<Severity, number>;
  findings_by_language: Partial<Record<Language, number>>;
  top_cwes: { cwe: string; count: number }[];
  functions_scored: number; functions_high_risk: number;
  recent_scans: ScanListItem[];
};
type ModelCardResponse = {
  available: boolean; model_version: string | null; model_card: ModelCard | null;
  graph_mode: GraphMode | null;
  rules_summary: { bandit_enabled: boolean; semgrep_rule_count: number };
};
```

`ModelCard` is the JSON in `ml/artifacts/cag-gnn-v1/model-card.json` (see 2.5); W7 returns it unchanged. If the artifact or model card is missing, `available=false`, `model_card=null`, and the response is still `200`. `/analytics/summary` is scoped to the current user and includes up to 5 `recent_scans`.

#### Health and JSON report — W1 and W7

`GET /health` (no auth, owner W1) returns `200` even when degraded:

```ts
type HealthResponse = {
  status: "ok" | "degraded";
  checks: {
    database: { ok: boolean; detail?: string };
    worker: { ok: boolean; queue_depth: number; active_scan_id: string | null };
    model: { ok: boolean; model_version: string | null; detail?: string };
    semgrep: { ok: boolean; version: string | null; detail?: string };
    bandit: { ok: boolean; version: string | null; detail?: string };
  };
};
```

W1 must not fail startup when the model artifact or Semgrep is missing; it reports the check as not ok. `status=ok` only when all five checks are ok.

JSON report shape (owner W7; same data as the HTML report):

```ts
type ScanReport = {
  report_version: "1.0"; generated_at: string;
  scan: { id: string; status: ScanStatus; created_at: string; completed_at: string | null; engine_version: string; model_version: string | null };
  scope: { source_kind: SourceKind; files: ScanFileInfo[]; limits: { max_files: number; max_total_bytes: number; allowed_extensions: string[] } };
  summary: ScanSummary;
  findings: Finding[];
  functions: FunctionSummary[];          // no graph JSON, top_nodes included
  methodology: {
    graph_mode: GraphMode; builder_version: string; model_version: string | null;
    model_card: ModelCard | null; statement: string; limitations: string[];
  };
};
```

#### Frontend routes and module boundaries

Routes (React Router, owner W8): `/` landing; `/login`; `/register`; `/app` dashboard; `/app/scan/new`; `/app/scans/:id` workspace; `/app/scans/:id/graph` Graph Explorer; `/methodology` public. `/app/**` requires a logged-in user (calls `/auth/me`; on 401 redirects to `/login` preserving intended path).

**Exact page/component module paths and named exports** (W0 creates compiling placeholders at these paths; the named owner replaces the file; W8's router imports them from these paths on day one):

| File | Named export | Owner |
|---|---|---|
| `frontend/src/features/landing/LandingPage.tsx` | `LandingPage` | W8 |
| `frontend/src/features/auth/LoginPage.tsx` | `LoginPage` | W8 |
| `frontend/src/features/auth/RegisterPage.tsx` | `RegisterPage` | W8 |
| `frontend/src/features/dashboard/DashboardPage.tsx` | `DashboardPage` | W9 |
| `frontend/src/features/scan-intake/NewScanPage.tsx` | `NewScanPage` | W9 |
| `frontend/src/features/workspace/ScanWorkspacePage.tsx` | `ScanWorkspacePage` | W9 |
| `frontend/src/features/graph/GraphTab.tsx` | `GraphTab({ scanId, functionId? })` | W10 |
| `frontend/src/features/graph/GraphExplorerPage.tsx` | `GraphExplorerPage` | W10 |
| `frontend/src/features/report/ReportTab.tsx` | `ReportTab({ scanId })` | W11 |
| `frontend/src/features/methodology/MethodologyPage.tsx` | `MethodologyPage` | W11 |

W8's router imports all page components from those paths. W9 imports `GraphTab` from `@/features/graph/GraphTab` and `ReportTab` from `@/features/report/ReportTab` inside the workspace tabs; W10/W11 keep those exports stable. Each component file default-exports nothing unless noted; use named exports only.

W8 exports from `src/lib/`: `apiRequest`, `ApiError { status, code, message, details }` (in `src/lib/api/client.ts`), the `api` grouped client (`api.auth`, `api.scans`, `api.results`, `api.reports`, `api.analytics`, `api.meta`, `api.health`) and `queryKeys` (both re-exported from `src/lib/api/index.ts`), `severityColor()`, `riskBandColor()`, `edgeTypeColor()`, `nodeKindColor()` (in `src/lib/colors.ts`), and shared constants. W9–W11 import from `@/lib/api`, `@/lib/colors`, `@/components/ui/*` and must not invent a second HTTP layer or new colour mapping. The frozen types file is `src/lib/api/types.ts`. W8 configures the Vite + tsconfig path alias `@/` → `frontend/src/` (W0's placeholder config has no alias; W8 adds it).

### 2.4 Database contract (PostgreSQL, one initial Alembic migration)

W0 writes `backend/app/models.py` and `backend/alembic/versions/0001_initial.py`; both are frozen after W0. Table and column names below are exact. Use native PostgreSQL enums named `severity`, `confidence`, `scan_status`, `source_kind`, `finding_source`, `function_status`, `risk_band` with the values from 2.2.

| Table | Columns |
|---|---|
| `users` | `id UUID PK`, `email VARCHAR(320) UNIQUE NOT NULL` (stored lower-case), `password_hash TEXT NOT NULL`, `display_name TEXT NULL`, `created_at TIMESTAMPTZ NOT NULL` |
| `scans` | `id UUID PK`, `user_id UUID FK→users ON DELETE CASCADE NOT NULL`, `status scan_status NOT NULL`, `stage TEXT NULL`, `progress SMALLINT NOT NULL DEFAULT 0`, `source_kind source_kind NOT NULL`, `engine_version TEXT NOT NULL`, `model_version TEXT NULL`, `summary JSONB NOT NULL DEFAULT '{}'`, `error_message TEXT NULL`, `created_at`, `started_at`, `completed_at TIMESTAMPTZ` |
| `scan_files` | `id UUID PK`, `scan_id UUID FK→scans ON DELETE CASCADE NOT NULL`, `filename TEXT NOT NULL`, `language TEXT NOT NULL`, `size_bytes INTEGER NOT NULL`, `content TEXT NOT NULL`, `sha256 CHAR(64) NOT NULL`, `diagnostics JSONB NOT NULL DEFAULT '[]'`; unique `(scan_id, filename)` |
| `findings` | `id UUID PK`, `scan_id UUID FK→scans ON DELETE CASCADE NOT NULL`, `file_id UUID FK→scan_files ON DELETE CASCADE NOT NULL`, `source finding_source NOT NULL`, `rule_id TEXT NOT NULL`, `title TEXT NOT NULL`, `message TEXT NOT NULL`, `explanation TEXT NOT NULL`, `remediation TEXT NOT NULL`, `cwe TEXT NULL`, `severity severity NOT NULL`, `confidence confidence NULL`, `start_line`, `end_line`, `start_col`, `end_col INTEGER NULL`, `evidence TEXT NULL`, `metadata JSONB NOT NULL DEFAULT '{}'` |
| `function_analyses` | `id UUID PK`, `scan_id UUID FK→scans ON DELETE CASCADE NOT NULL`, `file_id UUID FK→scan_files ON DELETE CASCADE NOT NULL`, `function_name TEXT NOT NULL`, `start_line INTEGER NOT NULL`, `end_line INTEGER NOT NULL`, `status function_status NOT NULL`, `risk_probability DOUBLE PRECISION NULL`, `risk_band risk_band NULL`, `graph JSONB NULL`, `top_nodes JSONB NOT NULL DEFAULT '[]'`, `diagnostics JSONB NOT NULL DEFAULT '[]'`, `model_version TEXT NULL` |

Indexes: `scans(user_id, created_at DESC)`, `findings(scan_id, severity, source)`, `function_analyses(scan_id, status)`, `scan_files(scan_id)`. `summary` stores the `ScanSummary` object from 2.3. `function_analyses.graph` stores the `CagGraph` object with each node carrying `attention` (a number for scored functions, `null` for graphs built without a model). `top_nodes` stores up to 10 `TopNode` objects. Scores are never stored for skipped/failed functions. A failed function has `graph=null`; a skipped function may carry its graph when the skip reason is `MODEL_UNAVAILABLE`.

### 2.5 Analyzer, CAG and ML contracts

These are Python interfaces imported by W3's worker. W0 creates stubs that import cleanly and raise/return "unavailable" outcomes; W4, W5 and W6 replace the internals. W3 must code only against these signatures.

**SAST (owner W4) — `app.analysis.sast`**

```python
@dataclass(frozen=True)
class SourceFile:
    id: str; filename: str; language: str; content: str

@dataclass(frozen=True)
class RawFinding:
    source: str; rule_id: str; title: str; message: str; explanation: str; remediation: str
    cwe: str | None; severity: str; confidence: str | None
    start_line: int | None; end_line: int | None; start_col: int | None; end_col: int | None
    evidence: str | None; metadata: dict[str, Any] = field(default_factory=dict)

@dataclass(frozen=True)
class AnalysisDiagnostic:
    code: str; severity: str  # "info" | "warning" | "error"
    message: str; file_id: str | None = None; filename: str | None = None
    details: dict[str, Any] | None = None

@dataclass
class SastOutcome:
    findings: list[RawFinding]; diagnostics: list[AnalysisDiagnostic]
    tools: dict[str, ToolStatus]  # keys "bandit", "semgrep"; rerun=True/False, ok, version, error
    findings_capped: bool = False

def run_sast(files: Sequence[SourceFile], workdir: Path) -> SastOutcome: ...
```

- `run_sast` returns all normalized findings (already ordered by severity then `start_line`, capped at 200, with `FINDINGS_CAPPED` diagnostic when capped). W3 inserts them as-is; it does not implement explanations or normalization.
- `workdir` is an empty per-scan temp directory owned by W3. W4 writes each file to `workdir/<file.id>/<basename>` so tool output can be mapped back to `file_id`, invokes tools with fixed argument lists and **no shell**, timeout **45 s per tool**, and never executes submitted code.
- Python files go to Bandit only. JS/TS/C/C++ files go to one Semgrep invocation with `--config <bundled rules dir> --json --metrics=off --disable-version-check`. Tool crash, timeout, missing binary or invalid JSON becomes an error diagnostic and `ToolStatus(ok=False)`; `run_sast` itself must not raise for these. Codes: `TOOL_MISSING`, `TOOL_TIMEOUT`, `TOOL_FAILED`, `TOOL_OUTPUT_INVALID`, `FINDINGS_CAPPED`, `UNSUPPORTED_LANGUAGE`.
- Every finding has non-empty `title`, `message`, `explanation`, `remediation`, and `cwe` either from rule metadata or `None` (never invented). Unknown rules get a generic explanation plus the tool's original message.

**CAG (owner W5) — `app.analysis.cag`**

```python
CAG_SCHEMA_VERSION = "cag-json-1"
CAG_BUILDER_VERSION = "1.0.0"   # bump only when graph semantics change

@dataclass(frozen=True)
class CagFile:
    file_id: str; filename: str; language: str; content: str

@dataclass(frozen=True)
class CagWarning:
    code: str; message: str

@dataclass
class CagFunctionResult:
    file_id: str; filename: str; function_name: str; start_line: int; end_line: int
    status: str                 # "ok" | "skipped" | "failed"
    graph: dict[str, Any] | None  # CagGraph (2.3) when status == "ok"
    warnings: list[CagWarning]

def analyze_cpp_files(files: Sequence[CagFile], max_functions: int | None = None) -> list[CagFunctionResult]: ...
```

- Input files are only `c`/`cpp`; other languages are ignored. The function extracts every top-level/namespace function definition (methods included when parseable), in file order. It must never raise for malformed or unsupported source: per-function failures become `skipped`/`failed` with warnings. `status="ok"` means the graph was built. Graph output must obey `CagGraph` (2.3), with all six edge keys in `edge_counts` (zero-filled) even in `lite` mode. `attention` is not set by W5.
- `max_functions` caps the number of `status="ok"` results; once reached, remaining functions are returned as `skipped` with warning `FUNCTION_LIMIT`. W3 passes `MAX_CAG_FUNCTIONS` (30).
- Warning codes: `PARSE_FAILED`, `NO_FUNCTION_BODY`, `UNSUPPORTED_CONSTRUCT` (with construct name in message), `NODE_LIMIT` (>300 nodes), `EDGE_LIMIT` (>4000 edges), `CONSTRUCTION_FAILED`, `FUNCTION_LIMIT`. Node kinds, edge directions, token limits and eligibility rules are exactly those in v0.4 Section 5.2–5.3. If data edges are dropped at Gate A, every graph has `mode="lite"`; otherwise `"full"`.
- Stored form: W3 adds `attention` to each node (or leaves absent/null) and computes `top_nodes`. W5 does not store to the database.

**ML inference (owner W6) — `app.analysis.ml`**

```python
@dataclass(frozen=True)
class GraphInput:
    key: str                    # W3 uses the function_analyses.id
    graph: Mapping[str, Any]    # CagGraph

@dataclass(frozen=True)
class MlScore:
    key: str; risk_probability: float; risk_band: str   # "low" | "medium" | "high"
    attention: dict[str, float]                          # node_id -> weight, sums to ~1.0
    model_version: str

class ModelUnavailable(RuntimeError): ...

def load_scorer(artifact_dir: Path) -> Scorer: ...        # raises ModelUnavailable
def artifact_status(artifact_dir: Path) -> ArtifactStatus: ...  # {ok, model_version, detail}

class Scorer(Protocol):
    model_version: str
    def score_graphs(self, inputs: Sequence[GraphInput]) -> list[MlScore]: ...
```

- `artifact_dir` comes from `MODEL_ARTIFACT_DIR` and points at a directory with the artifact layout below. `load_scorer` validates `manifest.json` SHA-256 hashes for `model.pt`, `vocab.json`, `config.json`, `thresholds.json`; any missing/corrupt/mismatched file raises `ModelUnavailable` with a safe message. `score_graphs` preserves input order and keys, runs under `torch.inference_mode()` in eval mode, never raises for a valid graph, and returns `risk_band` from `thresholds.json`. W6 owns any batching or caching inside.
- W3 behaviour: call `load_scorer` once before scoring the scan. On `ModelUnavailable`, score nothing, store built graphs with `attention` null and functions as `skipped` (diagnostic `MODEL_UNAVAILABLE`), and mark the scan `partial` if any graph exists. A graph that the scorer rejects makes that function `failed` (`SCORE_FAILED`) without failing the scan.

**Model artifact (owner W6) — `ml/artifacts/cag-gnn-v1/`**

| File | Contract |
|---|---|
| `model.pt` | PyTorch `state_dict` only (tensors), loadable with `torch.load(..., map_location="cpu", weights_only=True)`; model class lives in `app/analysis/ml/model.py` |
| `vocab.json` | `{"schema_version": 1, "specials": ["<PAD>", "<UNK>", "<STR>", "<NUM>"], "token_to_id": {token: int}}` |
| `config.json` | model hyperparameters and ordered `node_kinds` / `edge_types` lists used by the model (dimensions and layer count match the trained model) |
| `thresholds.json` | `{"low_max": number, "high_min": number, "selected_on": "validation"}`; `p < low_max → low`, `low_max ≤ p < high_min → medium`, `p ≥ high_min → high` |
| `metrics.json` | validation and test metrics, confusion matrices, baselines, split counts (same numbers as `docs/evaluation-report.md`) |
| `model-card.json` | object matching `ModelCard` below |
| `manifest.json` | `{"artifact_version": "cag-gnn-v1", "files": {"model.pt": "<sha256>", ...}}` for the four required files above |

```ts
type ModelCard = {
  schema_version: "model-card-1"; model_version: string; title: string; summary: string;
  intended_use: string; out_of_scope_use: string;
  dataset: {
    name: string; source: string; license: string; label_definition: string; caveat: string;
    counts: { raw: number; deduped: number; eligible: number; skipped: number; train: number; validation: number; test: number };
  };
  graph: { mode: GraphMode; builder_version: string; node_kinds: NodeKind[]; edge_types: EdgeType[]; caveat: string };
  training: { seed: number; epochs: number; batch_size: number; learning_rate: number; parameters: number; hardware: string; selected_threshold: number };
  evaluation: {
    split: "test";
    metrics: { accuracy: number; precision: number; recall: number; f1: number; roc_auc: number; pr_auc: number; brier: number;
               confusion_matrix: { tn: number; fp: number; fn: number; tp: number } };
    baseline_majority: { accuracy: number; f1: number };
    ablation_ast_only: { accuracy: number; f1: number; roc_auc: number } | null;
  };
  limitations: string[];
  citation: { paper: string; doi: string };
};
```

### 2.6 Configuration, environment and shared fixtures

`backend/app/core/config.py` (owner W2) loads settings from environment variables with safe development defaults. `.env.example` (W0) lists every variable with placeholders. Names are frozen:

| Variable | Default (dev) | Meaning |
|---|---|---|
| `ENV` | `development` | `development`, `test`, `production` |
| `DATABASE_URL` | `postgresql+psycopg://codeguardian:codeguardian@localhost:5432/codeguardian` | SQLAlchemy URL; Neon requires `?sslmode=require` |
| `JWT_SECRET` | `dev-change-me` (production must set a random 32+ char value) | HS256 signing key |
| `COOKIE_SECURE` | `false` | `true` in production; also forced true when `ENV=production` |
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
| `MAX_CAG_FUNCTIONS` | `30` | Functions scored/built per scan |
| `TOOL_TIMEOUT_SECONDS` | `45` | Per-tool timeout |
| `ENGINE_VERSION` | `0.1.0` | Stored on scans; bump with releases |
| `DEMO_USER_EMAIL` / `DEMO_USER_PASSWORD` | none | Used only by `backend/scripts/seed_demo.py` |

Relative defaults resolve against the `backend/` directory when running locally and against `/app/backend` in Docker. W2 reads the variables; W1 owns the Docker env values (`ENV=production`, `COOKIE_SECURE=true`, `MODEL_ARTIFACT_DIR=/app/ml/artifacts/cag-gnn-v1`, `FRONTEND_DIST_DIR=/app/frontend/dist`, `SEMGREP_RULES_DIR=/app/backend/rules/semgrep`, `EXPLANATIONS_DIR=/app/backend/rules/explanations`).

Shared fixtures (W0, `fixtures/`):

- `fixtures/sample-project/` — a tiny multi-language project used by demos and integration tests: `vulnerable.py` (Bandit-detectable issues), `app.js` (Semgrep JS rules), `buffer.c` (C rules plus functions suitable for CAG), `safe.c` (clean C for negative cases), `utils.ts` (TypeScript rule case). It must not contain real secrets or executable malware.
- `fixtures/sample-scan.json`, `sample-findings.json`, `sample-functions.json`, `sample-graph.json`, `sample-report.json`, `sample-model-card.json` — valid objects matching the 2.3 types, used by frontend mocks and contract tests. `sample-graph.json` covers all six edge types and all node kinds; `sample-model-card.json` includes every required `ModelCard` key with explicitly fake placeholder numbers and a `"fixture": true` marker that W6's real artifact never carries.

### 2.7 Frontend conventions

- Stack: React 18+ with TypeScript, Vite, React Router, TanStack Query; CodeMirror 6 (`@codemirror/*`, `@uiw/react-codemirror` is acceptable) for the code viewer; Cytoscape.js for graphs. **Plain CSS with CSS Modules + CSS custom properties** (no Tailwind, no large component library). W0 declares dependencies.
- Path alias: `@/` → `frontend/src/` (added by W8 in `vite.config.ts` and `tsconfig.app.json`); shared primitives import as `@/components/ui/<Name>`; W9–W11 import `@/lib/api`, `@/lib/colors` and each other's components only through the paths in 2.3 (`@/features/graph/GraphTab`, `@/features/report/ReportTab`).
- W8 owns `src/styles/tokens.css` (colours, spacing, radii, typography, focus ring) and `src/components/ui/` primitives (`Button`, `Card`, `Badge`, `Alert`, `Tabs`, `Spinner`, `EmptyState`, `ErrorState`, `SeverityBadge`, `RiskBandBadge`, `ConfidenceBadge`, `PageHeader`). W9–W11 import them and may add feature-local components inside their own folders. No second global stylesheet from other workstreams.
- Semantic colours must come from W8's helpers (`severityColor`, `riskBandColor`, `edgeTypeColor`, `nodeKindColor`) so HTML, CodeMirror markers, Cytoscape and reports use the same mapping. Light theme for app pages; dark code viewer; visible focus outlines; all controls keyboard reachable; respect `prefers-reduced-motion`.
- All API calls go through W8's `apiRequest` (same-origin, `credentials: "include"`, parses the error envelope into `ApiError`, on `401` from `/auth/me` the protected-route wrapper redirects to `/login`). Features use TanStack Query with the query keys exported by W8.
- User-controlled strings (filenames, code, rule messages, tool output) render as React text or CodeMirror documents; never via `dangerouslySetInnerHTML`, `innerHTML`, or raw HTML injection.
- UI copy states the interpretation boundary where relevant: SAST findings are line-level rule evidence; CAG risk is a function-level "security-defect risk" signal, not a CWE or exploit proof; skipped functions are shown, never hidden.

---

## Part 3 — Workstream specifications

Each workstream section below is self-contained enough to paste into a chat together with the kickoff prompt (1.3). "Owned paths" is write access; everything else is read-only. Workstreams must not create files outside their owned paths unless listed as a deliverable here.

### W0 — Foundation, Contracts & Repo Skeleton

**Branch:** `ws/w0-foundation` → merge to `main`; tag `foundation-v0`.
**Mission:** make the repository compile, test and run with placeholders, and freeze every shared contract so W1–W11 can work independently.

**Owned paths:** see 2.1 (W0 row). W0 creates every placeholder file before handing off.

**Tasks**

1. Create the repository skeleton from v0.4 Section 7, adapted to this document's paths: `backend/app/{main.py,db.py,models.py}`, `backend/app/core/`, `backend/app/api/v1/{auth,health,scans,findings,functions,reports,analytics,meta}.py`, `backend/app/schemas/`, `backend/app/services/`, `backend/app/worker/`, `backend/app/analysis/{sast,cag,ml}/`, `backend/app/reports/templates/`, `backend/alembic/`, `backend/rules/{semgrep,explanations,fixtures}/`, `backend/tests/`, `backend/scripts/`, `frontend/src/{app,lib/api,components/ui,styles,features/...}/`, `fixtures/`, `docs/contracts/`, `docs/handoffs/`. Add `__init__.py` files.
2. Write the contract documents under `docs/contracts/`: `api.md` (2.2–2.3), `database.md` (2.4), `analyzers-and-ml.md` (2.5–2.6), `frontend.md` (2.7), plus a copy of this document at `docs/workstreams.md` and of the master plan at `docs/product-plan.md`. Keep them faithful to Part 2; if you must clarify an ambiguity, record the decision in `docs/contracts/DECISIONS.md`.
3. Write dependency manifests once, completely: `backend/pyproject.toml` (FastAPI, Uvicorn, Pydantic + settings, SQLAlchemy, Alembic, psycopg, argon2-cffi, PyJWT, python-multipart, Jinja2, PyYAML, tree-sitter, tree-sitter-cpp, networkx, numpy, torch CPU, pytest + httpx dev deps), `backend/requirements-tools.txt` (`bandit`, `semgrep` for Linux/Docker), and `frontend/package.json` + lockfile (React, React Router, TanStack Query, CodeMirror 6 packages, Cytoscape + types, Vite, TypeScript, Vitest, Testing Library, jsdom, `@playwright/test`). Pin major versions compatible with Python 3.12 / Node 20. Other workstreams do not edit these files.
4. Implement `backend/app/models.py` exactly per 2.4 and one initial Alembic migration `0001_initial.py`. Configure Alembic to read `DATABASE_URL` from settings/environment.
5. Write Pydantic schemas in `backend/app/schemas/` (`common.py`, `auth.py`, `scans.py`, `results.py`, `meta.py`) and the mirror `frontend/src/lib/api/types.ts` for every type in 2.3, 2.5 and `ModelCard`. Use `snake_case` field names in both.
6. Create typed placeholder modules for every owned path of the later workstreams. Backend placeholders must import without side effects, expose the names in Part 2 (routers named `router`, `create_app()`, stubs for `run_sast`, `analyze_cpp_files`, `load_scorer`, `artifact_status`, worker `start_worker`/`stop_worker`/`mark_stale_scans_failed`, etc.) and return "not implemented / unavailable" outcomes rather than raising on import. Frontend placeholders: compiling `App.tsx` with the route table from 2.3 and placeholder page components at the final file locations (`DashboardPage`, `NewScanPage`, `ScanWorkspacePage`, `GraphTab`, `GraphExplorerPage`, `ReportTab`, `MethodologyPage`, `LoginPage`, `RegisterPage`, `LandingPage`).
7. Write `fixtures/` (2.6) including the sample project and valid JSON fixtures. Add a tiny `backend/tests/smoke/test_skeleton.py` that imports the app factory and contract schemas, validates every JSON fixture against its Pydantic model, and asserts the placeholder routes return JSON errors in the standard envelope. Add `frontend/src/test/smoke.test.tsx` that renders the placeholder app.
8. Add `.gitignore` (env files, `node_modules`, `.venv`, caches, build output, datasets under `ml/data/raw`, `*.pt` only if not under `ml/artifacts/` — the artifact must be committed), `.env.example` (2.6), and a short root `README.md` saying the full README is produced by W12.
9. Commit and report in `docs/handoffs/W0.md`: Python/Node versions, commands that passed, list of placeholder modules and their expected owners.

**Acceptance criteria**

- [ ] `pytest backend/tests/smoke` passes; every fixture in `fixtures/*.json` validates against the Pydantic schema and is structurally valid TypeScript per `types.ts`.
- [ ] `alembic upgrade head --sql` produces valid PostgreSQL DDL; if a Postgres instance is available, `alembic upgrade head` and `downgrade base` both succeed.
- [ ] `npm install && npm run build` and the frontend smoke test pass.
- [ ] The app starts with `uvicorn app.main:app` and every route in 2.3 exists (placeholders may return `501`/`503` envelopes).
- [ ] No real secrets, no feature implementations, no edits outside W0 paths.

### W1 — Infrastructure & Free Deployment

**Branch:** `ws/w1-infra`. **Depends on:** W0 only.
**Mission:** make the single-container app buildable, runnable locally with Postgres, deployable to a free Hugging Face Docker Space with Neon, and observable through a truthful health endpoint.

**Owned paths:** `docker/**`, `docker-compose.yml`, `.dockerignore`, `backend/app/api/v1/health.py`, `backend/app/services/health_service.py`, `backend/tests/infra/**`, `docs/deploy-free.md`, `docs/handoffs/W1.md`.

**Tasks**

1. Multi-stage `docker/Dockerfile`: stage 1 Node 20 builds `frontend` (`npm ci && npm run build`); stage 2 Python 3.12-slim runtime. Install backend deps, CPU-only PyTorch from the official CPU wheel index (keep the image small), and `backend/requirements-tools.txt`. Copy `backend/`, `ml/` (without raw datasets; artifact included when present), `frontend/dist`, `fixtures/`, `docker/entrypoint.sh`. Run as a non-root user, listen on `${PORT:-7860}`, no dev server, no autoreload, one Uvicorn worker process.
2. `docker/entrypoint.sh` + `docker/wait_for_db.py`: wait for the database with bounded retries, run `alembic upgrade head`, then `exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-7860}"`. Fail fast with a clear log if migrations fail. Never put secrets in the image.
3. Root `docker-compose.yml` for local development: `postgres:16` with a named volume and healthcheck, and the app service built from `docker/Dockerfile` with `DATABASE_URL`, `JWT_SECRET`, `ENV=development`, port `7860:7860`. Optional commented profile for a hot-reload backend is welcome but not required. `.dockerignore` excludes `.git`, `node_modules`, `.venv`, caches, tests' temp data, `ml/data/raw`, docs, and env files.
4. Implement `GET /api/v1/health` and `health_service.py` exactly per 2.3. Probes: DB `SELECT 1`; worker via `app.worker.worker.worker_status()` if available (report not ok when missing); model via `app.analysis.ml.artifact_status(settings.model_artifact_dir)`; Semgrep and Bandit via executable/package availability and version, cached in-process. Never raise; `status` is `ok` only if all five are ok. Do not require auth. Do not fail startup when the model artifact or Semgrep is absent.
5. Write `docs/deploy-free.md`: exact, current step-by-step for (a) Neon free project, database and connection string with `sslmode=require`; (b) Hugging Face Docker Space (free CPU, port 7860, secrets/variables `DATABASE_URL`, `JWT_SECRET`, `ENV=production`, `COOKIE_SECURE=true`); (c) pushing/deploying and checking `/api/v1/health`; (d) cold-start note and warming the Space before a demo; (e) a free backup route if HF free CPU is unavailable that day; (f) "never add a paid plan". Verify current limits/terms during the workstream and record the date checked; if a fact cannot be verified, label it "verify before Day 19" rather than inventing it.
6. Tests (`backend/tests/infra/`): health endpoint shape and degraded behaviour (monkeypatch probes), `wait_for_db`/entrypoint script logic where unit-testable. Add a short `docs/handoffs/W1.md` section "How to run locally" and "How to deploy".
7. If Docker and accounts are available in the workstream environment, run `docker compose up --build`, confirm migrations, `/api/v1/health`, and a hello-world public deploy. If not available, say exactly what was not run and give the exact commands for the user to run.

**Acceptance criteria**

- [ ] `docker compose up --build` builds from a clean checkout and serves `/api/v1/health`; DB check is ok, missing model/tool checks are honestly reported as not ok and the app still starts.
- [ ] Migrations run automatically once per container start; a second start is idempotent.
- [ ] Container has no secrets, no `node_modules`/build tools in the runtime stage where avoidable, no raw dataset, and runs as a single Uvicorn process.
- [ ] `docs/deploy-free.md` is complete enough for a person with no prior HF/Neon experience to deploy; steps reflect what was actually tested and are dated.
- [ ] No files outside W1 ownership were changed.

### W2 — Backend Platform, Auth & Ownership

**Branch:** `ws/w2-platform`. **Depends on:** W0 only.
**Mission:** provide the production app factory, configuration, security, error envelope, rate limiting, auth API, the single ownership helper and shared pytest fixtures.

**Owned paths:** `backend/app/main.py`, `backend/app/core/**`, `backend/app/db.py`, `backend/app/api/deps.py`, `backend/app/api/v1/auth.py`, `backend/app/services/auth_service.py`, `backend/app/services/ownership.py`, `backend/scripts/seed_demo.py`, `backend/tests/conftest.py`, `backend/tests/auth/**`, `backend/tests/ownership/**`, `backend/tests/platform/**`, `docs/handoffs/W2.md`.

**Tasks**

1. `app/core/config.py`: typed settings for every variable in 2.6, resolving relative paths from `backend/`; `app/core/errors.py`: `AppError(code, message, status_code, details)` plus handlers producing the 2.2 envelope for `AppError`, FastAPI validation errors (`VALIDATION_ERROR` with field details), HTTP errors and unexpected exceptions (safe 500, no stack trace in response). `app/core/security.py`: Argon2id hash/verify, JWT create/decode with expiry, cookie set/clear helpers. `app/core/logging.py`: request id + safe logging. `app/core/rate_limit.py`: small in-memory per-IP sliding window, resettable for tests, toggle from settings.
2. `app/db.py`: SQLAlchemy engine/session factory from settings; `get_db` dependency; `app/api/deps.py`: `get_current_user` (cookie → decoded JWT `sub` → existing user, else 401), `get_owned_scan` (via ownership service), optional client-IP helper.
3. `app/services/ownership.py`: `get_owned_scan(db, scan_id, user) -> Scan` returning 404 `NOT_FOUND` when missing, malformed UUID, or owned by another user. This is the only ownership implementation. Also a `user_owns_*` helper only if needed; W3/W7 must call `get_owned_scan`.
4. Auth endpoints in `app/api/v1/auth.py` per 2.3: register (validate email shape, password 8–128, lower-case email, unique → `EMAIL_TAKEN` 409; hash; insert; set cookie), login (generic `INVALID_CREDENTIALS` for unknown email or bad password, constant-time verify), logout (clear cookie), me. Apply rate limiting to register/login. `seed_demo.py` creates or updates the demo user from `DEMO_USER_EMAIL`/`DEMO_USER_PASSWORD` and prints a confirmation without printing the password.
5. `app/main.py`: `create_app()` with lifespan, security headers middleware, CORS not needed (same-origin; Vite proxies), each API router included, static SPA serving from `FRONTEND_DIST_DIR` with fallback to `index.html` for non-`/api` GET routes and JSON 404 (`NOT_FOUND`) for unknown `/api/*` paths. If the built SPA is missing in development, `/` may return a small JSON hint; `/api` must work regardless. On startup call `app.worker.worker.mark_stale_scans_failed()` then `start_worker()`; on shutdown call `stop_worker()`. Wrap worker startup failure so the API can still start and log it. Add `GET /api/v1/health` inclusion through the health router (W1 file). Security headers: `Content-Security-Policy` (`default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'`), `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `X-Frame-Options: DENY`. Ensure these headers do not break Cytoscape/CodeMirror inline styles (style-src allows inline styles; no inline scripts).
6. `backend/tests/conftest.py`: reusable fixtures used by all backend workstreams — `app`, `client` (unauthenticated `TestClient`), `db` session, `user_factory`, `auth_client` (logged in as fresh user A), `other_auth_client` (logged in as fresh user B), and a reset-database-per-test strategy using the configured Postgres test database (`TEST_DATABASE_URL` or `DATABASE_URL`). Add `TEST_DATABASE_URL` to settings as an optional variable documented in the handoff (not in `.env.example` if that would conflict with W0; if W0 did not include it, read it via `os.environ` in conftest only). Tests must not depend on execution order.
7. Tests: register/login/logout/me happy paths and errors; cookie flags in production mode; password hash is Argon2id; JWT expiry; rate limiting on/off; protected routes 401; `get_owned_scan` returns 404 for another user's scan and non-existent IDs; error envelope shape for validation, 404, 500; unknown `/api/*` returns JSON 404 while `/app/...` returns SPA index when `dist` exists (use a temp dist fixture). `seed_demo.py` test where practical.

**Acceptance criteria**

- [ ] All auth and ownership tests pass against Postgres; test fixtures are documented and usable by W3/W7 without editing `conftest.py`.
- [ ] Every error response follows `{error:{code,message,details}}`; unhandled exceptions never leak stack traces or secrets.
- [ ] Register/login set the `HttpOnly`, `SameSite=Lax` cookie (plus `Secure` in production); no token appears in a JSON body.
- [ ] Unknown `/api/*` never falls back to SPA HTML.
- [ ] Startup/shutdown call the W0 worker stubs safely; app starts even when the worker stub is a no-op or the DB is only needed at request time.
- [ ] No files outside W2 ownership were changed.

### W3 — Scan Intake, Queue & Worker Orchestration

**Branch:** `ws/w3-scan-pipeline`. **Depends on:** W2 (auth/ownership/fixtures), W4 (`run_sast`), W5 (`analyze_cpp_files`) — all merged before Wave 2 starts. W6's scorer may still be a stub until its branch merges.
**Mission:** own the scan lifecycle from validated upload to terminal result, including the in-process queue, single worker thread, orchestration, summaries and diagnostics.

**Owned paths:** `backend/app/api/v1/scans.py`, `backend/app/services/scan_service.py`, `backend/app/services/scan_validation.py`, `backend/app/services/summary_service.py`, `backend/app/worker/**`, `backend/tests/scans/**`, `backend/tests/worker/**`, `docs/handoffs/W3.md`.

**Tasks**

1. **Intake API** (`POST /scans`, multipart only) per 2.3: parse `mode=paste` or `mode=files`; optional `mode=zip` only if core work is complete and safe extraction is fully tested, otherwise `422 ZIP_UNSUPPORTED`. Validate limits, base-name-only filenames, duplicate names, extensions, NUL bytes/UTF-8 decoding, mixed unsupported/binary skipping. Create `Scan` + `ScanFile` rows and an initial `summary` in one transaction. Initialize the zero-filled summary (2.3) with `files_total` (accepted + skipped), `files_scanned` (accepted), `files_skipped`, `diagnostics` for skipped inputs, and `graph_mode` from the CAG module's `CAG_DEFAULT_MODE`. `engine_version` from settings. Commit, then enqueue the scan ID; return `202` with `ScanAccepted` and `Location`.
2. **Read/delete API**: `GET /scans` with `status`/`language` filters and pagination, newest first; `GET /scans/{id}` returning `ScanDetail` with file metadata; `GET /scans/{id}/files` returning contents and per-file diagnostics; `DELETE /scans/{id}` returning 204 and cascading. Use W2's `get_owned_scan` for every scan-scoped call. Summary for old/incomplete rows is defensive (fill missing keys before returning). List items include `summary`. Invalid enum query values → `422 VALIDATION_ERROR`.
3. **Summary service**: central functions to build a zero-filled summary, finalize it from DB rows plus scan-level diagnostics, count `findings_by_*`, `top_cwes`, `functions_*`, `functions_by_band`, and determine terminal status using the rule in 2.3. Keep intake diagnostics from the initial `scans.summary` when finalizing. `top_cwes`: only non-null CWE strings, count descending, then cwe ascending, max 10.
4. **Worker queue** (`app/worker/`): module-level `queue.Queue[str]`, one daemon worker thread, idempotent `start_worker()` / `stop_worker()`, `enqueue_scan(scan_id)`, `worker_status() -> {running, queue_depth, active_scan_id}`, `mark_stale_scans_failed()`. One scan at a time; queue is in-process and not persisted. `mark_stale_scans_failed` sets every `queued`/`running` scan to `failed`, `stage=failed`, `progress=100`, `completed_at=now`, safe `error_message` "Server restarted before the scan finished - resubmit.", and adds diagnostic `SERVER_RESTARTED` to its summary. A deleted scan ID picked from the queue is skipped safely.
5. **Scan processing** (`app/worker/tasks.py` or equivalent): per job, open a session; set `running`, `started_at`; commit stage/progress at checkpoints (`detecting` 5→`sast` 20→`cag` 50→`scoring` 70→`summarizing` 90→ terminal 100; CAG/scoring stages may be skipped when there are no C/C++ files). Create a temp dir, write nothing yourself except passing `SourceFile`s/`CagFile`s to the engines; always delete the temp dir in `finally`.
   - Stage SAST: call `run_sast(source_files, workdir)`, insert returned `Finding` rows (normalized fields mapped 1:1), collect diagnostics and tool statuses, commit before CAG. Catch any unexpected exception → diagnostic `SAST_FAILED`, continue.
   - Stage CAG: for C/C++ files call `analyze_cpp_files(cag_files, max_functions=settings.max_cag_functions)`. For each result create a `function_analyses` row id up-front (`uuid4`). `ok` results keep graph; `skipped`/`failed` keep diagnostics and null graph. Map `CagWarning`s to diagnostics with `stage="cag"`, filename and function name. Commit.
   - Stage scoring: if there are `ok` graphs, call `load_scorer(settings.model_artifact_dir)` once. On `ModelUnavailable`: every graph function becomes `skipped` with diagnostic `MODEL_UNAVAILABLE`, graph preserved with `attention: null`; scan can still be `partial`. Otherwise call `scorer.score_graphs([GraphInput(key=str(row.id), graph=row.graph) ...])`; for each score, merge `attention` into each node (nodes missing from the map get `null`), compute `top_nodes` (top 10 by attention descending, ties by node id) as `TopNode`, set `risk_probability`, `risk_band`, `status="scored"`, `model_version`. A per-function scorer error sets that function `failed` with `SCORE_FAILED` and null graph/score, never aborts others. Update `scans.model_version` when scored. Commit.
   - Finalize: call the summary service; terminal status per 2.3; set `completed_at`, `stage=done` (or `failed`), `progress=100`. On any unhandled exception, use already-committed outputs to decide `partial` vs `failed`, add `WORKER_ERROR` diagnostic or `error_message`, and always write a terminal status. Never leave a scan `running`.
6. **Tests** (`backend/tests/scans`, `backend/tests/worker`): intake validation matrix (paste, files, empty, too large, too many, duplicates, unsupported, binary, mixed skip diagnostics, zip error if unimplemented); pagination/filter/order; `GET files`; delete cascade; ownership via `other_auth_client` returns 404 for detail/files/delete; worker happy path with the fixture project (real W4/W5, real or stub scorer); summary zero-fill and terminal status rules; tool failure → partial; no C/C++ files; CAG skipped/failed function; missing/corrupt model → `MODEL_UNAVAILABLE` partial; per-function scorer failure; stale `queued`/`running` recovery; worker sequential order; deleted scan; unhandled exception terminalization. Use monkeypatch/fakes where the real ML artifact is not yet merged, but keep at least one real-path test using `fixtures/sample-project`.

**Acceptance criteria**

- [ ] All 2.3 scan endpoints behave exactly as specified, including status codes, error codes, pagination and ownership 404s.
- [ ] A scan submitted against the fixture project with W4/W5 merged reaches a terminal status, stores real findings, stores CAG graphs/functions, and its summary matches the DB rows.
- [ ] Missing model artifact produces `partial` with visible `MODEL_UNAVAILABLE` and does not lose SAST findings or built graphs.
- [ ] Startup recovery and worker crash paths always leave terminal statuses; no scan stays `running`.
- [ ] Worker is one thread, one scan at a time; API response does not wait for analysis.
- [ ] Tests pass without requiring network access; no files outside W3 ownership were changed.

### W4 — SAST Engines, Rules & Deterministic Explanations

**Branch:** `ws/w4-sast`. **Depends on:** W0 only.
**Mission:** turn Python, JS/TS and C/C++ source into reliable, normalized findings using Bandit and Semgrep OSS with original local rules and deterministic explanations.

**Owned paths:** `backend/app/analysis/sast/**`, `backend/rules/semgrep/**`, `backend/rules/explanations/**`, `backend/rules/fixtures/**`, `backend/tests/sast/**`, `docs/sast-rules.md`, `docs/handoffs/W4.md`.

**Tasks**

1. Implement the `run_sast(files, workdir) -> SastOutcome` contract in 2.5 using the types in `app/analysis/sast/types.py`. Resolve `SEMGREP_BIN`, `SEMGREP_RULES_DIR`, `EXPLANATIONS_DIR`, `TOOL_TIMEOUT_SECONDS` from the environment with defaults relative to the backend directory (do not import W2 settings; W4 runs before W2 is merged). Tools run as subprocesses with fixed argument lists, `shell=False`, cwd inside `workdir`, timeout 45 s, sanitized environment, and files written to `workdir/<file.id>/<basename>`.
2. **Bandit adapter** for `.py` files only: run Bandit JSON mode on the written Python files, parse results, map `test_id`/`test_name`, severity (`HIGH/MEDIUM/LOW → high/medium/low`), confidence, line range, code evidence (truncate to ~400 chars), CWE from Bandit's issue CWE if present (else `None`). Explanation/title/remediation come from the explanation index; unknown tests get the generic template with the original message.
3. **Semgrep adapter** for JS/TS/C/C++ files: one invocation with our local rules directory, `--json`, `--metrics=off`, `--disable-version-check`, no registry/network config. Parse results, map `check_id`, path back to `file_id`, line/column span, message, severity (`ERROR→high`, `WARNING→medium`, `INFO→low`; document this mapping), confidence from metadata, CWE from metadata. Only findings from files we submitted are accepted.
4. **Original rules** under `backend/rules/semgrep/{javascript,c_cpp}/`. Deliver **at least 12 high-confidence rules** (minimum acceptable is 10: at least 6 JS/TS + 4 C/C++; 12–20 is the target). Start from v0.4 Section 4.5: JS/TS — `eval`, `new Function`, dynamic `child_process` execution, `innerHTML`/`outerHTML`/`document.write`, `dangerouslySetInnerHTML`, weak hash (`md5`/`sha1`), hardcoded secret, permissive TLS rejection; C/C++ — `gets`, unbounded `strcpy`/`strcat`/`sprintf`, risky `scanf` family, `system`/`popen` with non-literal command, format-string misuse, hardcoded secret. Use precise patterns and `pattern-not`/`metavariable-regex` to suppress obvious safe cases. Rule `id` prefix `cg.` (for example `cg.js.eval`, `cg.c.strcpy`). Metadata must include `cwe` (one CWE string), `confidence`, `title`, `references` where useful, and `category: security`. Do not copy rules from the Semgrep registry; these must be original and reviewed.
5. **Fixtures and tests**: for every rule, `backend/rules/fixtures/<rule-id>/vulnerable.<ext>` and `safe.<ext>` (or equivalent documented layout) — each rule must report at least one finding on its vulnerable fixture and zero on its safe fixture. Also test a mixed fixture through `run_sast`; unknown-rule generic explanation; severity/CWE mapping; capped findings (if testable without 200 findings, unit-test the cap helper); missing binary → `TOOL_MISSING` diagnostic and no exception; timeout → `TOOL_TIMEOUT` (inject a fake process/helper); invalid JSON → `TOOL_OUTPUT_INVALID`; path→file_id mapping; evidence truncation and HTML-unsafe text preserved as plain text; `max` finding ordering. Tests requiring Semgrep/Bandit binaries use `skipif` only when missing and log the reason; record in the handoff whether they actually ran in Linux/Docker.
6. **Explanations** under `backend/rules/explanations/` (JSON or YAML, one index or one file per rule): for every bundled rule and every common Bandit test we expect, provide `title`, `cwe` (or `null`), `explanation`, `remediation`, `references`. Unknown rules get a generic template function using the original tool message. Text is deterministic, plain, concise, and does not overclaim (for example "can allow code execution if input is attacker-controlled"). `docs/sast-rules.md` lists every rule, CWE, severity, what it detects, known false positives and its safe fixture. Tests assert every bundled rule id has an explanation entry and no template contains unescaped placeholders.

**Acceptance criteria**

- [ ] Frozen `SourceFile`/`RawFinding`/`SastOutcome` types and `run_sast` signature are unchanged; W3 can call `run_sast` without knowing tool details.
- [ ] At least 10 (target 12–20) original rules with smoke tests; every bundled rule has vulnerable + safe fixtures, an explanation entry and metadata CWE.
- [ ] With Bandit and Semgrep installed, the fixture project (2.6) produces normalized findings in `SastOutcome` with non-empty title/explanation/remediation; `findings_capped` and tool diagnostics behave as specified.
- [ ] No network access at scan time; rules never fetch the Semgrep registry.
- [ ] `run_sast` converts all expected tool/parse failures into diagnostics/statuses rather than raising.
- [ ] Tests pass and `docs/sast-rules.md` is accurate; no files outside W4 ownership were changed.

### W5 — CAG Builder (scoped C/C++, statement-level)

**Branch:** `ws/w5-cag`. **Depends on:** W0 only.
**Mission:** implement the CAG-inspired graph builder behind `analyze_cpp_files`, with deterministic output, golden tests and honest eligibility diagnostics.

**Owned paths:** `backend/app/analysis/cag/**`, `backend/tests/cag/**`, `docs/cag-design.md`, `docs/handoffs/W5.md`.

**Tasks**

1. Implement the 2.5 types and `analyze_cpp_files(files, max_functions=None)`. Export `CAG_SCHEMA_VERSION = "cag-json-1"`, `CAG_BUILDER_VERSION = "1.0.0"`, and `CAG_DEFAULT_MODE` (`"full"` normally; `"lite"` only if Gate A invokes the fallback). `mode="lite"` drops all `data` edges (keep `ast`, `cfg`, `control`, `dom`, `postdom`), sets every graph's `mode="lite"` and still zero-fills all six `edge_counts`. Record the choice and reason in `docs/cag-design.md`.
2. **Extraction:** use `tree-sitter` + `tree-sitter-cpp` on each file. Extract function definitions (including namespace/class methods/out-of-line definitions where parseable) with name, start/end line (1-based) and body. Files that fail to parse yield `skipped` with `PARSE_FAILED`; declarations without bodies are not functions. Unsupported functions become `skipped` with a specific warning (`UNSUPPORTED_CONSTRUCT`, `NODE_LIMIT`, `EDGE_LIMIT`, etc.) and never raise. Once `max_functions` `ok` graphs exist, further functions are `skipped` with `FUNCTION_LIMIT`.
3. **Statement-level graph:** one node per executable statement / control predicate, plus synthetic `ENTRY` and `EXIT`. Flatten compound wrappers. Assign stable ids (`n0…`), 1-based lines/columns from the parse tree, `text` from the source segment, `tokens` = at most 10 identifiers/keywords/literals with comments stripped and string/number literals normalized to `<STR>`/`<NUM>`. Map syntax to the `NodeKind` enum; unknown expression/declaration statements become `expression-other`/`block-other`. Set `is_synthetic` for ENTRY/EXIT.
4. **Edges (all six, per v0.4 5.2):** `ast` (controlling statement → directly nested statement); `cfg` (execution successor with edge label `true`/`false`/`epsilon`; sequence, `if/else`, `while`, `do-while`, `for`, `switch/case/default` with fallthrough approximated, `break`, `continue`, `return`, nested blocks; all reachable paths end at EXIT via return or fallthrough); `dom` (immediate dominator → node); `postdom` (immediate post-dominator → node); `control` (post-dominator frontier of CFG edges, predicate → controlled statement); `data` (intraprocedural reaching definitions for local scalar variables and parameters, def statement → use statement with `label=variable name`; pointer/field/array/global dependencies are conservatively omitted and documented). Unreachable statements are omitted from the graph and documented; if nodes cannot reach EXIT (for example a guaranteed-infinite loop), skip the function with an explicit warning rather than inventing post-dominators. Deduplicate identical `(source, target, type, label)` edges; never emit dangling edges or self-loops except where semantically valid (document any).
5. **Limits/validation:** enforce ≤300 nodes and ≤4000 edges after construction (`NODE_LIMIT`, `EDGE_LIMIT`). Build `stats` (`node_count`, `total_edges`, all six `edge_counts`) and `warnings`. JSON output must be plain dict/list/str/int/float/bool/None and must not contain `attention`.
6. **Golden fixtures and tests** (`backend/tests/cag/`): straight-line, if, if/else, nested if, while, do-while, for, switch with break/fallthrough, early return, break/continue, simple data flow, multiple definitions at a join, pointer/array conservative case, unsupported `goto`/asm/try, oversized function, malformed source, function cap, multiple functions, `max_functions`, determinism (same input twice → equal graph), and `lite` mode. For each golden fixture assert the exact or invariantly specified CFG successors, all nodes reachable/end at EXIT, `dom`/`postdom` each form a tree rooted at ENTRY/EXIT with N−1 edges, control edges for known predicates, data labels for known variables, node kinds/tokens, edge counts, no duplicates/dangling edges, and expected skipped warnings. Include an invariant checker helper used across fixtures. Run the builder on the C files in `fixtures/sample-project` and record the result.
7. Write `docs/cag-design.md`: supported subset, node/edge semantics, algorithms (CFG construction, iterative dominators, post-dominator frontier, reaching definitions), approximations, limits, lite-mode fallback, deviations from the paper (statement-level, token embedding instead of Word2Vec), and known gaps for the full project.

**Acceptance criteria**

- [ ] `analyze_cpp_files` never raises for malformed/unsupported files and always returns deterministic results.
- [ ] All six edge types are present with the correct direction in `full` mode; `lite` mode has no `data` edges and is labelled everywhere.
- [ ] All golden/invariant tests pass, including limits, skip diagnostics and determinism; graphs validate against `CagGraph` in 2.3.
- [ ] `CAG_DEFAULT_MODE` and both version constants are exported; the graph has no `attention` field before scoring.
- [ ] `fixtures/sample-project` C files produce at least one valid graph or a documented skip reason.
- [ ] `docs/cag-design.md` matches the implementation; no files outside W5 ownership were changed.

### W6 — ML Dataset, Training, Artifact & Inference

**Branch:** `ws/w6-ml`. **Depends on:** W0 and W5 (merged before Wave 2 starts).
**Mission:** train and evaluate the pure-PyTorch CAG GNN on a real public dataset, export a reproducible artifact with honest metrics, and implement the inference scorer used by W3.

**Owned paths:** `ml/**`, `backend/app/analysis/ml/**`, `backend/tests/ml/**`, `docs/evaluation-report.md`, `docs/model-card.md`, `docs/handoffs/W6.md`.

**Tasks**

1. **Data:** use Devign via CodeXGLUE as primary (verify the current public source and licence yourself and record URL, access date and checksum); if unavailable or licence-unclear, fall back to public SARD/Juliet C/C++ and document its synthetic nature. Put download/preparation scripts and manifests in `ml/data/`; raw and large processed files stay untracked (`ml/data/raw`, `ml/data/processed` ignored). Do not commit raw data that the licence does not allow; commit scripts, split manifests (ids/hashes) and final metrics.
2. **Preprocessing** (`ml/training/preprocess.py`): parse the chosen dataset, deduplicate exact/normalized functions, create grouped train/validation/test splits (~70/15/15) by project/commit where metadata allows, or a documented grouped split otherwise. Build graphs with the **production** `app.analysis.cag.analyze_cpp_files` (no second builder). Keep eligible graphs only; cap at up to 6,000 eligible functions if needed; record exact counts at each stage (raw, deduped, eligible, skipped by construct/limit, train/val/test, label balance per split). Verify no function text/hash overlap across splits and record the check. Save split manifests and the graph dataset path; document how to reproduce.
3. **Model** (`backend/app/analysis/ml/model.py`, shared with training): token vocabulary from the training split only (top ~5,000 tokens + `<PAD>`, `<UNK>`, `<STR>`, `<NUM>`); token embedding 32 mean-pooled over the ≤10 tokens; node-type embedding 16; input projection to 64; two relation-aware GIN-style layers (sum neighbours per edge type with `index_add_`, per-relation linear map, self term, MLP, LayerNorm, residual; dropout 0.2); attention pooling with scalar score per node stored as `attention`; small MLP classifier to one logit; sigmoid probability. Pure PyTorch, CPU-friendly, no PyTorch Geometric.
4. **Training and evaluation** (`ml/training/train.py`, `evaluate.py`, `baselines.py`): fixed seeds, validation early stopping, validation-only threshold selection (`low_max`, `high_min`), test touched once for final metrics. Report accuracy, precision, recall, F1, ROC-AUC, PR-AUC, Brier, confusion matrix and support for the full CAG model; majority-class baseline is mandatory; AST-only retrain is optional (store `ablation_ast_only: null` in the model card if not done). Run at least one full training/evaluation and record logs. Inspect misclassified examples briefly for the error-analysis section. Never invent or copy numbers.
5. **Artifact export** to `ml/artifacts/cag-gnn-v1/` exactly per 2.5: `model.pt` (state_dict only, weights_only-safe), `vocab.json`, `config.json`, `thresholds.json`, `metrics.json`, `model-card.json` (matches `ModelCard` in 2.3; no `fixture` field), `manifest.json` (SHA-256 of the first four required files). Commit the artifact (small). Keep `model-card.json`, `metrics.json` and `docs/evaluation-report.md` numerically identical.
6. **Inference** (`backend/app/analysis/ml/{artifact,model,predict}.py`): implement `load_scorer`, `artifact_status`, `Scorer.score_graphs` per 2.5. Verify manifest hashes, use `weights_only=True`, CPU, eval mode, `inference_mode`; handle graphs with any subset of edge types and node kinds; preserve key order; attention returned for every node and normalized; thresholds applied from the artifact. On missing/corrupt artifact raise `ModelUnavailable` with a safe message; `artifact_status` returns ok/detail without raising. No network access at inference.
7. **Tests** (`backend/tests/ml/`): artifact manifest passes; missing/tampered file → `ModelUnavailable`; scoring `fixtures/sample-graph.json` returns ordered results, probability in [0,1], valid band, attention keys = node ids and sums to ~1; deterministic under fixed artifact; batching/order preservation; `artifact_status` truthfulness; a tiny training-step smoke test on synthetic graphs if runtime allows. A full training run is not part of pytest.
8. **Docs:** `docs/evaluation-report.md` with dataset provenance/licence, split counts, leakage checks, hyperparameters, thresholds, all metrics/baselines, error analysis, limitations; `docs/model-card.md` mirroring `model-card.json`; update handoff with exact commands to reproduce preprocessing/training/evaluation and the artifact checksums.

**Acceptance criteria**

- [ ] Real dataset downloaded from the recorded public source (or documented fallback), with licence/access notes and reproducible preprocessing scripts; no raw data committed if large or restricted.
- [ ] `ml/artifacts/cag-gnn-v1/` contains all seven files, loads through `load_scorer`, passes manifest verification, and its `model-card.json` validates against `ModelCard`.
- [ ] `docs/evaluation-report.md` and `metrics.json` contain real measured metrics for the full CAG model and majority baseline on a held-out test split; numbers agree everywhere; no test-set tuning.
- [ ] `load_scorer`, `artifact_status` and `score_graphs` match 2.5 exactly; W3 can score a real graph from W5 end-to-end.
- [ ] Inference works on CPU within a few seconds for 30 graphs; tests pass; no files outside W6 ownership were changed.

### W7 — Results, Reports, Analytics & Meta API

**Branch:** `ws/w7-results-api`. **Depends on:** W0 and W2 (merged in Wave 1). W3/W4/W6 may not be merged yet; code against the frozen models/contracts and seed test data directly.
**Mission:** expose stored results, build consistent JSON and printable HTML reports, compute user-scoped analytics, and serve the model card. No analysis logic lives here.

**Owned paths:** `backend/app/api/v1/{findings,functions,reports,analytics,meta}.py`, `backend/app/services/{findings_service,functions_service,report_service,analytics_service,meta_service}.py`, `backend/app/reports/**`, `backend/tests/results/**`, `backend/tests/reports/**`, `docs/handoffs/W7.md`.

**Tasks**

1. **Findings** (`GET /scans/{id}/findings`): resolve ownership with `get_owned_scan`; apply `severity`, `source`, `language`, `cwe`, `file_id` filters and pagination; order by severity (critical→info), `start_line` ascending (nulls last), filename, id; join `scan_files` to fill `filename` and `language`; return `Finding` fields exactly. Unknown enum filter values → 422. Return `total` before pagination.
2. **Functions and graph:** `GET /scans/{id}/functions` returns all `FunctionSummary` ordered by filename then `start_line`, no graph JSON; `risk_probability` may be null for skipped/failed; `top_nodes` and diagnostics come from stored JSON. `GET /scans/{id}/functions/{fid}/graph` checks both scan ownership and that `fid` belongs to the scan (else 404), returns `{function, graph}`; `graph` may be null. Do not load all graphs for list endpoints.
3. **Reports** (`GET /scans/{id}/report?format=json|html`): terminate with `409 SCAN_NOT_READY` while `queued`/`running`; allow `completed`, `partial`, `failed` terminal scans (failed reports show diagnostics and zero findings honestly). Build one `ScanReport` service object per 2.3 (scope limits constants from settings, summary, findings, functions without graph, methodology + model card loaded from `MODEL_ARTIFACT_DIR/model-card.json` or null, standard limitation statements). JSON: `application/json`, attachment filename. HTML: Jinja2 template `app/reports/templates/report.html.j2`, autoescape on, self-contained inline CSS with print styles (`@media print`), white background, readable typography, sections: header/metadata, scope & limits, summary, diagnostics (if any), findings (severity, file:line, CWE, source, message, explanation, remediation, evidence), function risks (score/band/top nodes/skipped reasons), methodology & limitations, model version, citation. No external CSS/JS/fonts required to print; do not execute or trust source content. Handle zero findings/functions and very long text without breaking layout.
4. **Analytics** (`GET /analytics/summary`): user-scoped only, aggregate across all that user's scans: scan totals by state (`scans_in_progress` = queued+running), findings totals by severity and language, top CWEs (non-null, count desc, cwe asc, max 10), functions scored/high-risk, and 5 most recent scans as `ScanListItem` (with zero-filled summary). Must be correct when the user has no scans (all zeros/empty lists).
5. **Meta** (`GET /meta/model-card`, public): load and validate `model-card.json` from `MODEL_ARTIFACT_DIR`; if missing/invalid return `available=false, model_version=null, model_card=null, graph_mode=null` with HTTP 200 and no sensitive path/error detail. `rules_summary.semgrep_rule_count` = number of rules in YAML files under `SEMGREP_RULES_DIR` (load YAML safely; skip unreadable files); `bandit_enabled` = Bandit importable. Keep no secrets in the response.
6. **Tests** (`backend/tests/results`, `backend/tests/reports`): seed users/scans/files/findings/functions directly with fixtures; findings filters/order/pagination/total; functions exclude graph; graph 200 and 404 for wrong scan/function; ownership 404 with `other_auth_client` on every endpoint; report 409 while running; JSON shape/types and methodology; HTML content-type, autoescape test with `<script>` in filename/evidence/explanation, and presence of print CSS; failed-scan report; analytics scoping (user B's data never appears) and empty state; meta available with `fixtures/sample-model-card.json` copied into a temp artifact dir and unavailable when missing/invalid. Contract tests assert response models validate against the Pydantic schemas.

**Acceptance criteria**

- [ ] Every 2.3 results/report/analytics/meta endpoint works with seeded data and matches the frozen schemas, status codes and error envelope.
- [ ] Ownership is enforced through W2's helper; no cross-user data appears in lists, graphs, reports or analytics.
- [ ] JSON and HTML reports show the same findings/functions/summary and include methodology, model version and limitations.
- [ ] HTML report escapes all untrusted content and prints cleanly to PDF from a browser without external resources.
- [ ] No analysis, scan validation or worker logic is added here; no files outside W7 ownership were changed.

### W8 — Frontend Foundation, Auth & Landing

**Branch:** `ws/w8-frontend-foundation`. **Depends on:** W0 only.
**Mission:** give every other frontend workstream a compiling app, typed API layer, visual system and auth-protected shell, plus the public landing and auth pages.

**Owned paths:** `frontend/src/main.tsx`, `frontend/src/app/**`, `frontend/src/lib/**` (except frozen `types.ts`), `frontend/src/components/**`, `frontend/src/styles/**`, `frontend/src/features/auth/**`, `frontend/src/features/landing/**`, `frontend/vite.config.ts`, `frontend/tsconfig*.json`, `frontend/index.html`, `frontend/src/test/**`, `docs/handoffs/W8.md`. (Dependency manifests and `types.ts` are frozen W0 files.)

**Tasks**

1. **App/config:** React + TypeScript + Vite setup with `vite.config.ts` dev proxy `/api` → `VITE_API_PROXY_TARGET` (default `http://localhost:8000`), build output `dist`, Vitest + jsdom config and test setup. `index.html` with `<div id="root">`, title, no inline scripts. Strict TypeScript.
2. **API layer** (`src/lib/api/`): `apiRequest<T>(path, init?)` using `fetch` with `credentials: "include"`, JSON parsing, `204` handling, `ApiError {status, code, message, details}` parsed from the 2.2 envelope, and network-error normalization. Build `FormData` correctly for `POST /scans` (do not set `Content-Type` manually). Export typed functions for every endpoint in 2.3 grouped as `api.auth`, `api.scans` (create/list/get/delete/files), `api.results` (findings/functions/graph), `api.reports` (`reportJson`, `reportHtmlUrl`), `api.analytics`, `api.meta`, `api.health`; export query-key factories for auth, scans, scan, files, findings, functions, graph, analytics and meta. Other workstreams will read this file; keep names stable and documented in the handoff.
3. **Auth:** `AuthProvider` loads `/auth/me` once, exposes `user`, `login`, `register`, `logout`, `isLoading`; `ProtectedRoute` redirects unauthenticated users to `/login?next=<path>` and returns them after login. Router in `src/app/router.tsx` registers every route from 2.3 and imports final page components (`LandingPage`, `LoginPage`, `RegisterPage`, `DashboardPage`, `NewScanPage`, `ScanWorkspacePage`, `GraphExplorerPage`, `MethodologyPage`) plus a NotFound page. App shell (`/app/**`) has header/nav (Dashboard, Methodology, New scan, user email, logout), skip link, main landmark and responsive layout.
4. **Design system:** `src/styles/tokens.css` with a calm light security-workbench palette (neutral surfaces, one accent, dark code surface, semantic severity/risk/status colours with adequate contrast, spacing/radius/type scale, focus ring, monospace stack). `src/lib/colors.ts` exports `severityColor(severity)`, `riskBandColor(band)`, `edgeTypeColor(type)`, `nodeKindColor(kind)` with distinct consistent colours for `ast`, `cfg`, `control`, `data`, `dom`, `postdom` and all node kinds; export CSS variables for the same values. Primitives in `src/components/ui/`: `Button`, `Card`, `Badge`, `Alert`, `Tabs`, `Spinner`, `EmptyState`, `ErrorState`, `SeverityBadge`, `RiskBandBadge`, `ConfidenceBadge`, `PageHeader` (props typed, forwardRef where useful, accessible disabled/focus states). Other workstreams use these; document props in the handoff.
5. **Landing page** (`features/landing`): public `/` with value proposition, three-layer pipeline (SAST → CAG GNN → report), honest "CAG-inspired prototype, security-defect risk" statement, sample finding/risk preview built from `fixtures` data or static markup (no fake live API calls), links to Login/Register/Methodology. Expressive but lightweight; responsive.
6. **Auth pages** (`features/auth`): `/login`, `/register` forms with labels, inline validation (email shape, password 8–128, display name optional), loading state, API error display (`INVALID_CREDENTIALS`, `EMAIL_TAKEN`, `RATE_LIMITED`), links between pages, redirect to `next` or `/app`. If already logged in, visiting login/register redirects to `/app`.
7. **Tests:** Vitest + Testing Library for `apiRequest` (success, error envelope, network failure, 204), auth provider/protected route behaviour and login/register form validation with mocked fetch. Render the full router with mocked auth to confirm all route components mount. `npm run build` must succeed.

**Acceptance criteria**

- [ ] `npm run build` and W8 tests pass; all 2.3 routes resolve, `/app/**` is protected, login redirects to `next` or `/app`.
- [ ] Typed API functions/query keys cover every 2.3 endpoint and parse errors into `ApiError`; cookie credentials are always included.
- [ ] Tokens, colour helpers and UI primitives are exported and documented; colours for severity/risk/edges/node kinds are distinct and consistent.
- [ ] Landing and auth pages are responsive, keyboard accessible and free of unescaped HTML injection.
- [ ] No backend endpoints are required to run W8's tests; no files outside W8 ownership were changed.

### W9 — Dashboard, Scan Intake & Scan Workspace UI

**Branch:** `ws/w9-workspace-ui`. **Depends on:** W0 and W8 (merged in Wave 1). W3/W7 backend routes are being built in the same wave; UI must run against mocks/fixtures and switch to the real client without changes.
**Mission:** the logged-in user's whole scan journey: dashboard/history, new-scan form, scan workspace with polling, findings list/detail, dark code viewer with finding context, and the Functions tab that hosts the graph view.

**Owned paths:** `frontend/src/features/dashboard/**`, `frontend/src/features/scan-intake/**`, `frontend/src/features/workspace/**`, `frontend/src/features/findings/**`, `frontend/src/features/functions/**`, `docs/handoffs/W9.md`.

**Tasks**

1. **Dashboard** (`/app`, `DashboardPage`): uses `api.analytics.summary()` and `api.scans.list()` via TanStack Query. Shows stat cards (total scans, completed/partial/failed/in-progress, findings by severity, high-risk functions), a top-CWE list, a recent-scans table (status badge, stage/progress for in-progress, files/findings counts, created time, link to workspace) and an empty state with a prominent "New scan" action. Refetch/poll in-progress rows every 2 s only while any scan is non-terminal. Friendly loading/error/retry states using W8 primitives.
2. **New scan** (`/app/scan/new`, `NewScanPage`): tabs `Paste code` and `Upload files` (ZIP hidden; do not advertise it if W3 returns `ZIP_UNSUPPORTED`).
   - Paste: filename input (default `snippet.py`, with extension hint) + CodeMirror editor; live validation that the extension is supported.
   - Files: drag-and-drop + file picker (multiple), client-side checks for allowed extensions, ≤20 files, ≤1 MB total, no path separators; show each selected file with size and remove button.
   - Submit builds `FormData` and calls `api.scans.create`, shows server errors by code (`PAYLOAD_TOO_LARGE`, `TOO_MANY_FILES`, `UNSUPPORTED_FILE`, `BINARY_FILE`, `DUPLICATE_FILENAME`, `EMPTY_SCAN`, `RATE_LIMITED`, `VALIDATION_ERROR`) as accessible alerts, and on `202` navigates to `/app/scans/:id`.
   - Note on the form: "Submitted code is analyzed as text only; it is never executed or compiled." Mention supported languages.
3. **Workspace shell** (`/app/scans/:id`, `ScanWorkspacePage`): header with scan id, status badge, source kind, created time, engine/model version, "New scan" and Delete (confirm dialog → `api.scans.delete` → navigate to `/app`). Poll `GET /scans/{id}` every 2 s while `queued`/`running`; stop on terminal status and invalidate findings/functions/report/analytics queries. Show a stage/progress panel with the pipeline steps (`detecting → sast → cag → scoring → summarizing`) while running, error state with `error_message` for `failed`, and a diagnostics/limitations banner for `partial` and `completed` when diagnostics exist. Tabs (deep-linkable via `?tab=`): **Overview**, **Findings**, **Functions**, **Graph** (or Graph inside Functions), **Report**. The shell composes:
   - `OverviewTab`: summary counts by severity/source/language, top CWEs, functions by risk band, files table, diagnostics list, limitation copy ("CAG risk is a function-level security-defect signal, not a specific CWE or proof of exploitability"; show `graph_mode` full/lite).
   - `FindingsTab` and `FindingDetail` (in `features/findings`).
   - `FunctionsTab` (in `features/functions`): table of functions with file, name, lines, status, risk probability, risk band, top-node summary; selecting a row opens the detail drawer and the graph (import `GraphTab` from W10's `features/graph`; W10 owns that component, W9 passes `scanId` and `functionId`). Handle null graphs.
   - `ReportTab` imported from W11's `features/report` — only a one-line import in the workspace tab list; do not implement it.
4. **Findings** (`features/findings`): list with filters (severity, source, language, CWE, file) and pagination backed by `GET /scans/{id}/findings`; each row shows severity badge, title, rule id, file:line, CWE, source. Selecting a finding opens the detail panel with message, explanation, remediation, evidence, metadata (escaped text), and the code viewer (`CodeMirror 6`, read-only, dark theme, file content from `GET /scans/{id}/files`, line highlight/scroll to `start_line…end_line`, marker gutter). HTML/JS/CSS/TS syntax modes via CodeMirror language packages already declared by W0. Never inject report/tool HTML.
5. **States and polish:** every tab handles loading, empty, API error, and in-progress states; mobile layout stacks panels; keyboard operable tabs and filters; visible focus; avoid layout shift while polling; show absolute/relative timestamps clearly.
6. **Tests** (`features/**/__tests__`): mock `fetch` or use MSW-free simple fetch stubs; Dashboard renders cards/table and empty state; NewScanPage validation and error-code mapping, successful submit navigates; Workspace shows running then completed with tabs and diagnostics banner; Findings filters/pagination update queries and detail renders escaped text; Functions table handles skipped/failed rows. Run `npm run build` and the test suite. Use W8 primitives and colour helpers only.

**Acceptance criteria**

- [ ] Dashboard, New scan, Workspace, Findings and Functions work end-to-end against the frozen API client; when W3/W7 are merged no component code needs changing to talk to the real backend (only mock removal in tests).
- [ ] Polling stops at terminal status, invalidates dependent queries, and never leaks intervals/timers on unmount.
- [ ] Paste and files flows send multipart exactly per 2.3; all listed error codes show clear accessible messages.
- [ ] Findings detail highlights the correct lines in the code viewer; all untrusted strings render as text.
- [ ] The workspace imports `GraphTab` and `ReportTab` from their final paths and passes `scanId`/`functionId`; empty, partial and failed scans are all presentable.
- [ ] `npm run build` and W9 tests pass; no files outside W9 ownership were changed.

### W10 — Graph Explorer UI

**Branch:** `ws/w10-graph-explorer`. **Depends on:** W0 and W8 (merged in Wave 1). Data comes from `GET /scans/{id}/functions/{fid}/graph`; tests use `fixtures/sample-graph.json`.
**Mission:** make the CAG graph understandable and inspectable: a Cytoscape canvas with function selection, edge-type filters, attention focus, node inspection, stats and an accessible table fallback, plus a full-page Graph route.

**Owned paths:** `frontend/src/features/graph/**`, `docs/handoffs/W10.md`.

**Tasks**

1. **Exports:** `GraphTab({ scanId, functionId? }: { scanId: string; functionId?: string })` and `GraphExplorerPage` (route `/app/scans/:id/graph`). `GraphTab` is embedded by W9 in the workspace; it includes its own function picker and data fetching so it works standalone. `GraphExplorerPage` renders page header + `GraphTab` and reads optional `?function=` from the URL, syncing selection to the URL.
2. **Data:** `api.results.functions(scanId)` for the picker (group `scored` first, then `ok` unscored; disable or label skipped/failed with reason, but allow selecting a scored/skipped-with-graph function), `api.results.graph(scanId, fid)` for graph JSON. Handle `graph: null` with an explanatory empty state (show function diagnostics/skip reason). Cache via TanStack Query with W8 keys.
3. **Graph rendering (`CytoscapeGraph`):** initialize Cytoscape.js once per mounted graph with deterministic layout (`dagre` is optional; if unavailable use `breadthfirst`/`cose` with fixed seed/`preset` fallback), `min-height` ~520px, responsive resize observer, cleanup `cy.destroy()` on unmount. Style nodes by `kind` using `nodeKindColor(kind)` and shape/icon distinction, `ENTRY`/`EXIT` synthetics visibly distinct, line numbers in labels, truncate long text with full text in inspector. Edges colored by `type` via `edgeTypeColor(type)` (line style dash for non-cfg edges; labels for `cfg` true/false and `data` variable names on hover or always for data when clear). Selected node highlighted with attention-scaled ring/size when scoring exists (`node.attention` 0–1; scale radius between fixed min/max). No crashes on graphs with 0 nodes or no attention data.
4. **Controls:** edge-type toggles for `ast`, `cfg`, `control`, `data`, `dom`, `postdom` (all on by default; toggling uses `cy.edges('[type="…"]').style('display', …)`, never rebuilds graph), node-kind legend, "Fit", "Zoom in/out", "Reset", layout selector (Hierarchy / Force) if implemented, and an **Attention focus** toggle (when scored): dim non-top-N nodes/edges and highlight the top 5–10 `top_nodes`. Show a legend that lite mode hides `data` edges and a "full/lite" badge from `graph.mode`.
5. **Inspector panel:** selected node shows kind, text, tokens (chips), lines, id, synthetic flag, attention weight; selected edge shows source→target, type, label. Clicking a top-node in a side list selects and centers it. Show graph stats (`node_count`, `total_edges`, per-type `edge_counts`) and warnings. If `function.status` is `skipped`/`failed`, show a clear notice and diagnostics above the canvas.
6. **Table fallback (`GraphTableView`):** toggle between Graph and Table; table lists nodes (id, kind, line, text, attention) and edges (source, target, type, label) with the same filters applied; this is the accessible equivalent, keyboard navigable. Ensure controls have labels and the canvas has an accessible description (`aria-label`, text summary).
7. **Tests:** render `GraphTab` with mocked API returning `sample-graph.json`; mock Cytoscape in jsdom (or use `cytoscape` headless) to test that filters toggle classes/styles, function switching refetches, null graph shows diagnostics, inspector updates on selection, table fallback shows all nodes/edges, lite mode hides data toggle. `npm run build` passes.

**Acceptance criteria**

- [ ] `GraphTab` and `GraphExplorerPage` exported from the agreed paths; `GraphTab` works embedded in W9 and standalone with URL-synced function selection.
- [ ] All six edge types and all node kinds are visually distinguishable via W8 colour helpers; lite/full mode is labelled; missing attention handled.
- [ ] Edge filters, attention focus, node/edge inspector, stats, warnings and table fallback all work on a real `CagGraph` and on `fixtures/sample-graph.json`.
- [ ] No memory leaks (Cytoscape destroyed, observers/listeners removed); responsive and keyboard accessible.
- [ ] `npm run build` and W10 tests pass; no files outside W10 ownership were changed.

### W11 — Report Tab & Methodology / Model-card UI

**Branch:** `ws/w11-reports-methodology`. **Depends on:** W0 and W8 (merged in Wave 1). W7's report/meta endpoints are built in the same wave; use fixtures `sample-report.json`, `sample-model-card.json` in tests.
**Mission:** give users downloadable JSON and printable HTML reports from inside the workspace, and a public methodology page that explains the pipeline and shows the real model card (or an honest unavailable state).

**Owned paths:** `frontend/src/features/report/**`, `frontend/src/features/methodology/**`, `docs/handoffs/W11.md`.

**Tasks**

1. **Exports:** `ReportTab({ scanId }: { scanId: string })` and `MethodologyPage` (public route `/methodology`).
2. **ReportTab:**
   - Fetches scan status (`api.scans.get(scanId)`). While `queued`/`running`, show an in-progress state ("Report is available when the scan finishes") and poll every 2 s; if request returns `409 SCAN_NOT_READY`, treat it the same. For terminal scans (`completed`/`partial`/`failed`), show a report-ready panel with scan metadata, summary (files, findings by severity, functions by band), and links/buttons: **Download JSON** (`GET /scans/{id}/report?format=json` via same-origin link with `download` attribute or fetch+blob so cookies are sent and errors are handled), **Open printable HTML** (`/api/v1/scans/{id}/report?format=html`, new tab), and **Print / Save as PDF** (open the HTML report in a new tab and call `window.print()`, or an inline `<iframe src=html>` with a Print button that calls `iframe.contentWindow.print()` on load; choose the reliable approach and document it). Note under the buttons: "Use your browser's Print → Save as PDF; no server-side PDF is generated."
   - Optionally show a compact on-page report preview (`ReportTab` calls `api.reports.reportJson(scanId)` for terminal scans and renders summary, findings grouped by severity, function risks, methodology/limitations) using W8 primitives, so the user can read the report without downloading. Render untrusted strings as text only.
   - Failed scans: show the honest report still available (diagnostics/message) or the error state if the endpoint fails; handle 404 with a not-found message.
   - Do not build a second report HTML generator on the client; the authoritative HTML is the backend's. Use the preview only as a summary.
3. **MethodologyPage** (`/methodology`, public, readable logged out):
   - Hero: "How CodeGuardian AI analyzes code" + a plain statement that this is a university prototype, statement-level CAG-inspired graph, risk labels mean "security-defect risk".
   - Pipeline diagram (accessible HTML/CSS or inline SVG, no external images): Intake → Static analysis (Bandit for Python, Semgrep OSS with original rules for JS/TS/C/C++) → CAG-style graph (AST, CFG, PDG/data, dominator, post-dominator, control) → pure-PyTorch GNN with attention pooling → deterministic explanations + JSON/printable HTML report. Mark the C↔CAG→GNN path as C/C++ only.
   - "What this is / is not" section: prototype scope, no code execution, no LLM, no claim of CWE-level ML prediction or exploit proof, limitations from the model card.
   - **Model card section** from `api.meta.modelCard()`: when `available` and `model_card` present, render model version, dataset name/source/licence/counts/caveat, graph mode/builder version, training summary, evaluation metrics table (accuracy, precision, recall, F1, ROC-AUC, PR-AUC, Brier, confusion matrix), majority baseline, optional AST-only ablation, limitations and citation (`paper`, `doi`). When unavailable, show a calm empty state ("Model card not available in this deployment yet") and still show `rules_summary` (Bandit enabled, Semgrep rule count). `ModelCard` fields are in 2.3 / 2.5; W7 returns the artifact JSON unchanged.
   - Link back to Home / Login; `/methodology` must be reachable from the landing page, the app shell and the public footer (W8 already routes it; W11 provides the page).
4. **Tests:** `ReportTab` shows in-progress state for running scans and calls no report endpoint; terminal state shows buttons with correct hrefs; JSON preview renders escaped `<script>` text as text; failed scan handled; `MethodologyPage` renders available model card (mock `api.meta.modelCard` with `fixtures/sample-model-card.json`), unavailable state, and static pipeline sections; all tests with mocked API. `npm run build` passes.

**Acceptance criteria**

- [ ] `ReportTab` and `MethodologyPage` exported at the agreed paths; the workspace can render `ReportTab` for terminal and in-progress scans.
- [ ] JSON download, printable HTML open, and browser print-to-PDF flow work against the W7 endpoints; no client-side PDF library, no external assets required for printing.
- [ ] Methodology page explains the three layers, the prototype boundaries and limitations in plain language, and renders the real model card when present and an honest placeholder when not.
- [ ] All user/model-card strings render as text; responsive and keyboard accessible.
- [ ] `npm run build` and W11 tests pass; no files outside W11 ownership were changed.

### W12 — Integration, End-to-End QA, Security Check & Release

**Branch:** `ws/w12-integration` (or direct merge coordinator work on `main` after all waves are merged; W12 owns the final merge commits and release tag `prototype-v0.1`). **Depends on:** W0–W11 merged into `main`.
**Mission:** turn the merged branches into one verified working system, apply any approved contract changes, fix cross-component defects, run the end-to-end and public smoke journeys, finish docs and tag the prototype.

**Owned paths:** everything, but only for integration fixes, contract changes and release artifacts: `e2e/**`, `docs/architecture.md`, `docs/demo-script.md`, `docs/handoffs/W12.md`, `README.md`, `.github/workflows/ci.yml` (optional but recommended), `scripts/**`, plus minimal fixes in any file needed to make the integrated system work (record every cross-owned edit in the handoff, with the file, reason and tests). Contract files may be amended only here.

**Tasks**

1. **Merge audit:** confirm all branch merges happened in the order in Part 4; run backend tests, frontend tests and build on `main`. Produce `docs/handoffs/W12.md` with a checklist of W0–W11 handoffs, open contract change requests and unresolved issues. Apply approved contract change requests minimally and consistently across Pydantic, TypeScript, docs and tests; bump `docs/workstreams.md` version.
2. **Wiring check:** ensure `app/main.py` includes every router and the SPA; verify `POST /scans` → worker → `run_sast` + `analyze_cpp_files` + `load_scorer` → results endpoints → UI workspace → graph → report/methodology all use the real modules (no placeholder remains: search for `NotImplemented`/"not implemented"/placeholder stubs). Confirm startup migration path via Docker.
3. **End-to-end journey (Playwright, `e2e/`):** start the app (docker compose or local uvicorn + Postgres; CI may use a service container or a local test database), run against fixture data:
   - Register → redirected to `/app` → logout → login wrong password shows error → login → dashboard empty state.
   - New scan via paste (Python vulnerable fixture) → workspace shows running → completed/partial → findings list and detail highlight line → report tab downloads JSON → printable HTML opens.
   - New scan via files (`fixtures/sample-project/*`) → workspace Functions tab lists functions with risk band (or honest skipped state if model artifact absent — adjust test to the committed artifact state) → Graph tab renders nodes, toggles edge type, selects node, table fallback → Report tab → methodology page shows model card.
   - Ownership: second user cannot open first user's scan URL (404 page/error state).
   - Delete scan → gone from dashboard.
   Keep E2E deterministic: seeded demo user or registered random email; no reliance on public network.
4. **Security & hygiene pass:** verify security headers on HTML/API responses; cookies `HttpOnly`/`SameSite`/`Secure` in production; no secrets or `.env` in git; no stack traces or paths in error bodies; upload limits and filename validation work through the real multipart path; HTML report script injection test with a crafted finding filename/evidence; no code execution anywhere (search subprocess calls; `shell=False`); dependencies pinned; `.gitignore` excludes datasets/venv/node_modules; artifact committed and manifest valid.
5. **Free public deployment:** follow `docs/deploy-free.md` to deploy the merged image to the free Hugging Face CPU Space with Neon; set secrets in the Space; run migrations via startup; check `/api/v1/health` (record the honest status object; `ok` expected only if all checks pass), then run a **public smoke script/test** against the public URL: register/login, paste scan, poll to terminal, open findings/graph/report, methodology/model card. Warm the Space before timing; record cold start. If deployment is blocked on the user's account, document the exact missing step and what was verified locally.
6. **Docs and demo:** root `README.md` (what it is, honest scope, zero-budget stack, features, architecture diagram, local setup with Docker and without, env vars, tests, dataset/artifact provenance, model-card summary, limitations, license note); `docs/architecture.md` (component diagram, data flow, request/scan sequence, module ownership map, decision log); `docs/demo-script.md` (a 5–8 minute graduation-demo walkthrough mapping each step to the CAG paper concepts and the three layers, with screenshots placeholders to fill); confirm `docs/evaluation-report.md`, `docs/model-card.md`, `docs/sast-rules.md`, `docs/cag-design.md`, `docs/deploy-free.md` exist and match reality.
7. **Release:** tag `prototype-v0.1`, push branch and tag, optionally enable GitHub Actions CI (backend pytest with Postgres service, frontend build+test, docker build). Write `docs/handoffs/W12.md`: what was tested (commands and results), public URL, health snapshot, known limitations, deferred items for the full project (Section 5.6), and a short "what to do in week 4+" list.

**Acceptance criteria**

- [ ] All backend and frontend tests pass on `main`; Playwright E2E journey passes locally and (when credentials exist) against the public URL.
- [ ] No placeholder stubs remain on the critical path; a real scan through the UI produces real SAST findings, CAG graphs, model scores (or an honest degraded state), and a report.
- [ ] Security checklist passes; no secrets committed; no untrusted HTML injection in app or HTML report.
- [ ] Public free deployment is live and its health/status is recorded truthfully; public smoke test passes or the exact blocking step is documented.
- [ ] README, architecture, demo script and handoff complete; release tagged.
- [ ] Contract changes (if any) are reflected in Pydantic, TypeScript, docs and tests together.

---

## Part 4 — Parallel execution playbook

### 4.1 Dependency graph and waves

```text
W0 (foundation, sequential, main)
 └─ Wave 1 (branch from main after W0 merged)
     ├─ W1 infra          ─┐
     ├─ W2 platform/auth   ├─ merge order: W2 → W4 → W5 → W8 → W1
     ├─ W4 sast            │  (W3 needs W2/W4/W5; W6 needs W5)
     ├─ W5 cag             │
     └─ W8 frontend base  ─┘
 └─ Wave 2 (branch from main after Wave 1 merged)
     ├─ W6 ml             ─┐
     ├─ W3 scan pipeline   ├─ merge order: W6 → W3 → W7 → W9 → W10 → W11
     ├─ W7 results api     │  (W3/W7 share main schema; W9 mounts W10/W11 components)
     ├─ W9 workspace ui    │
     ├─ W10 graph ui       │
     └─ W11 report/method ─┘
 └─ Wave 3
     └─ W12 integration → release tag prototype-v0.1
```

Why these waves: Wave 1 components have no dependency on each other's code (W1 needs only W0 settings, W2 needs only W0 models/schemas, W4 and W5 are pure libraries behind frozen interfaces, W8 needs only frozen types). Wave 2 starts only after all of Wave 1 is on `main` so W3 imports a real `run_sast`, `analyze_cpp_files`, `get_owned_scan` and test fixtures; W6 imports the real CAG builder; W7 imports the real `get_owned_scan`, `conftest.py` and error helpers; W9/W10/W11 import the real W8 primitives, API client and colours (and can still mock HTTP in tests until W3/W7 merge).

**Parallelism caps:** run at most 5 chats in Wave 1 and 6 in Wave 2 at once. If a chat blocks because a contract is ambiguous, it writes a contract change request and continues against its best local interpretation; do not let it edit frozen files. W6's dataset download/training is the longest single task; start W6 first in Wave 2.

### 4.2 Git workflow (one worktree per chat)

Run these commands from the repository root (`C:\Users\nitin\Documents\Opencode\codeguardian-ai` when the repo is created by W0; the exact folder is chosen when implementation starts).

```bash
# One-time: create repo, initial commit from W0, then main is the integration branch
git init -b main
git add -A && git commit -m "chore: W0 foundation, contracts and repo skeleton"
git tag foundation-v0

# Per workstream (example: W4)
git worktree add ../cg-w4-sast -b ws/w4-sast main
# Open the chat with working directory = ../cg-w4-sast
# ... workstream commits on ws/w4-sast ...
git push -u origin ws/w4-sast

# Merge to main (one at a time, in the order below, after tests pass)
git checkout main && git pull
git merge --no-ff ws/w4-sast
# run backend tests + frontend build/tests on main
git push origin main
```

- Branch names: `ws/w1-infra`, `ws/w2-platform`, `ws/w3-scan-pipeline`, `ws/w4-sast`, `ws/w5-cag`, `ws/w6-ml`, `ws/w7-results-api`, `ws/w8-frontend-foundation`, `ws/w9-workspace-ui`, `ws/w10-graph-explorer`, `ws/w11-reports-methodology`, `ws/w12-integration`.
- Worktree folder names: `cg-w0-foundation`, `cg-w1-infra`, … next to the main repo (or anywhere the user prefers; each chat's working directory must be its own worktree, never the main repo for two chats at once).
- **Wave 1 merge order:** W2 → W4 → W5 → W8 → W1. W2 first because W4's status says it doesn't import W2; W1 is last because its Dockerfile copies `ml/` and runs migrations; actually order within independent branches is not critical, but keep it fixed so conflict checks are predictable. After each merge run tests on `main` before the next merge.
- **Wave 2 merge order:** W6 → W3 → W7 → W9 → W10 → W11. W6 first so W3 has the real scorer when it merges; W3 then W7 because both touch backend services only indirectly (disjoint files), then frontend: W9 imports `GraphTab`/`ReportTab` from W10/W11's final paths, which exist as W0 placeholders and are replaced when W10/W11 merge. If W9 merges before W10/W11, the placeholder components must still compile; after W10/W11 merge, run the frontend build again.
- **Conflict rule:** if `git merge` conflicts, do not resolve by discarding either side. The coordinating chat (or W12) resolves in a dedicated merge commit, runs tests, and records the resolution in that wave's handoff notes. A conflict in a frozen contract file means someone edited it out of process — stop and inspect.
- **Commit style:** short imperative messages with the workstream prefix, e.g. `w4: add semgrep javascript eval rules`. Do not rewrite `main`.
- Branches are merged and kept (not deleted) until the release tag, so W12 can inspect history.

### 4.3 Contract change protocol

The frozen contracts in Part 2 are the only coupling between workstreams. They are expected to be sufficient; still, reality may demand a change.

1. Any workstream that finds a gap **does not edit** `docs/contracts/**`, `backend/app/models.py`, `backend/app/schemas/**`, `backend/alembic/versions/0001_initial.py`, `frontend/src/lib/api/types.ts`, `backend/pyproject.toml` or `frontend/package.json`. It codes against the current contract and records the issue at the end of `docs/handoffs/W<n>.md` under `## Contract change requests` using this shape:
   ```markdown
   ### CCR-<W><n>: <short title>
   - Contract: <file/section>
   - Problem: <what is insufficient or ambiguous>
   - Proposed change: <exact fields/routes/types/schema>
   - Impact: <which workstreams need to change and how>
   - Workaround used meanwhile: <how the current code was written>
   - Urgency: blocker | before Wave merge | nice-to-have
   ```
2. The coordinating chat collects CCRs at each wave boundary (and whenever a blocker is reported), decides accept/reject/defer, and records the decision in `docs/contracts/DECISIONS.md`.
3. **Only W12 (or the coordinating chat acting as W12 during a wave boundary) applies accepted changes** in one small commit touching contract files + affected stubs/tests, then informs the affected chats. If a change is needed mid-wave, it is applied on `main`, merged into each running branch (`git merge main` inside the worktree), and the chats rebase their work on it.
4. Every contract change must update in the same commit: contract docs, Pydantic schemas, TypeScript `types.ts`, fixtures if shapes changed, and the W0 smoke tests.
5. Adding a new optional JSON field is backward-compatible if it is nullable/optional and ignored by existing consumers; renaming/removing fields or changing endpoints is a breaking change and needs W12 sign-off.

### 4.4 Wave checkpoints (coordinating chat runs these)

| Checkpoint | Commands | Pass condition |
|---|---|---|
| After W0 | `cd backend && pytest tests/smoke`; `cd frontend && npm ci && npm run build && npm test -- --run`; `alembic upgrade head --sql >/dev/null` | All pass; contracts committed; tag `foundation-v0`; W0 handoff exists |
| After each Wave 1 merge | `pytest` (backend), `npm run build`, `npm test -- --run` (frontend) | No regressions; frozen files unchanged except by W12; handoff present for merged workstream |
| After Wave 1 complete | Docker smoke if available; check `git diff foundation-v0 -- docs/contracts backend/app/models.py frontend/src/lib/api/types.ts` is empty | Contracts untouched; Wave 2 can branch |
| After each Wave 2 merge | same backend + frontend checks | Green; Wave 2 handoffs present |
| After Wave 2 complete | A real fixture scan via API produces findings + graphs + scores + report; frontend build passes; no placeholders on critical path | W12 starts |
| After W12 | Playwright journey, security checks, public smoke | All pass or exceptions documented |

### 4.5 What "done" means for every workstream

- Tasks in its section implemented; acceptance boxes ticked with evidence (command + result), not guesses.
- Its own tests added and passing; no skipped test hiding a required behaviour (a `skipif` for a missing optional binary must be recorded in the handoff).
- `docs/handoffs/W<n>.md` written using the template in 5.4.
- Changes committed on its branch, nothing outside its owned paths modified (verify with `git diff --name-only main...HEAD`).
- No paid service, API key, network call at scan time, code execution, or secret committed.
- Honest reporting: anything incomplete is listed under "Unresolved issues" with what remains, not marked done.

### 4.6 Practical tips for running parallel chats

- Paste the kickoff prompt (1.3) plus the full W-section into each chat, or point the chat at this file's section. Do not rely on chat memory from another workstream chat.
- Start W0 alone, wait until its handoff is merged, then fan out. Do not start W1–W11 before `foundation-v0` exists.
- Each chat should be told its worktree path and branch explicitly; never let two chats share a directory.
- Ask each chat to finish with the handoff file and a "status line" listing tests run and any contract change requests; use that line when deciding whether to merge.
- If a Wave 1 chat is slow, start Wave 2 only for the backend pieces that do not depend on the missing branch, or wait — Wave 2 is short enough. Never start W3 without W4/W5 merged.
- Keep a simple table (outside this document is fine, e.g. `PROGRESS.md` in the repo once implementation starts) tracking each workstream's state: `todo → running → branch ready → merged → verified`.
- W6 (ML data download and training) may run longest; begin it first when Wave 2 opens and let W3 use the real artifact as soon as W6's branch is merged (before W3 finishes, W3 should test both the missing-artifact and real-artifact paths).

---

## Part 5 — Final integrator agent brief

### 5.1 Copy-paste prompt for the W12 integration chat

```text
You are the W12 integration and release agent for CodeGuardian AI (three-week zero-budget
prototype). All workstreams W0–W11 have been implemented on branches and merged into main
in the documented order; some may have contract change requests or unfinished notes.

Read first:
1. docs/workstreams.md (this document) — Part 2 (contracts), Part 3 W12 section, Part 4.
2. docs/handoffs/W0.md through W11.md — every "Contract change requests" and
   "Unresolved issues" section.
3. docs/contracts/DECISIONS.md and docs/evaluation-report.md / docs/model-card.md.
4. The v0.4 master plan (product scope and honest-claims rules).

Your job:
A. Audit repository state: list merged branches/worktrees, run backend tests, frontend
   tests and build on main; record exact commands and results in docs/handoffs/W12.md.
B. Apply approved contract change requests consistently (Pydantic, SQLAlchemy models +
   migration if needed, TypeScript types, docs, tests). Nothing else is frozen from you.
C. Verify every endpoint in docs/workstreams.md §2.3 exists and matches its schema; search
   for leftover placeholders/stubs on the critical path and replace or document them.
D. Verify the real pipeline end-to-end: register → login → submit fixtures/sample-project
   (paste and files) → scan reaches terminal status with real SAST findings, CAG graphs,
   GNN scores (or explicit MODEL_UNAVAILABLE partial state) → findings, functions, graph,
   JSON/HTML report, analytics, model card.
E. Write and run the Playwright E2E journey in e2e/ (W12 section lists the steps) and a
   public smoke check. Do not fake results; if Docker, Neon, HF or a browser is unavailable
   in your environment, say exactly what was not run and provide commands for the user.
F. Security/QA pass: headers, cookies, error envelopes, ownership 404s, upload limits,
   HTML report escaping, no code execution, no secrets, no paid services.
G. Documentation and release: README.md, docs/architecture.md, docs/demo-script.md,
   docs/deploy-free.md truthful and tested; optional CI workflow; tag prototype-v0.1;
   push main and tag; write docs/handoffs/W12.md with public URL, health snapshot,
   verification evidence, known limitations and the week-4+ backlog.

Rules: fix cross-component bugs minimally; every cross-owned edit is listed in the
handoff with file, reason and test. Keep the zero-budget rule (no paid plans, no API keys
that cost money). Keep claims honest: "security-defect risk" for the GNN, CAG-inspired
statement-level graph, prototype scope. Commit your work; do not rewrite history.
```

### 5.2 What the integrator may and may not change

- **May:** any file, to fix integration defects, apply approved contract changes, add E2E tests, docs, CI, release metadata.
- **May not:** add paid services/dependencies, claim functionality that was not verified, silently change model metrics or CAG schemas without updating docs/tests/artifact manifests, or delete another workstream's tests to make the suite pass.
- **Escalation:** if a workstream delivered something that contradicts the contract and fixing it is large, either fix minimally behind the frozen interface or mark the feature as a documented limitation for the prototype (with the user informed).

### 5.3 Merge-conflict hot spots to expect

| Area | Files | Why | Resolution |
|---|---|---|---|
| Dependencies | `backend/pyproject.toml`, `frontend/package.json` | Workstreams may want a new package | Only W0/W12 edits; workstream requests in handoff; W12 adds it once |
| Router/static serving | `backend/app/main.py` | W0 imports routers; W2 owns the file | W2 includes W0 routers; W12 verifies all routes; no other chat edits it |
| Shared pytest fixtures | `backend/tests/conftest.py` | W3/W7 need fixtures | W2 writes a broad set in Wave 1; others use `monkeypatch` locally, never edit conftest (request additions via handoff) |
| Frontend router | `frontend/src/app/router.tsx` | W8 registers all pages | W8 imports pages from final W0 paths; W9–W11 only replace placeholders at those paths |
| Workspace tabs | `frontend/src/features/workspace/**` | W9 composes W10/W11 components | W9 imports `GraphTab`/`ReportTab` from their final paths; W10/W11 keep exports stable |
| TS API types | `frontend/src/lib/api/types.ts` | Every frontend chat reads it | Frozen W0; changes only via CCR/W12 |
| `.env.example` | root | W1/W2/W6 add variables | Frozen W0 with all variables in 2.6; W12 updates if a CCR is approved |
| HTML report CSP | backend headers + report inline CSS | Report uses inline CSS; CSP allows `style-src 'self' 'unsafe-inline'` | W2's CSP is written to allow inline styles only; W12 tests that the report renders under it |

### 5.4 Handoff template — `docs/handoffs/W<n>.md`

Every workstream writes this file at the end of its work; W12's handoff additionally includes public URL and release notes.

```markdown
# W<n> — <Workstream name> handoff

- Branch: ws/<...> (commit <short sha>)
- Date: YYYY-MM-DD
- Status: complete | complete with caveats | blocked

## What was built
- <3–8 bullets referencing the tasks in docs/workstreams.md>

## Files owned/changed
- <paths>

## Commands run and exact results
- `<command>` → <pass/fail/result summary>

## Not run / environment limits
- <e.g. "Docker not available in this environment; commands for the user: ...">

## Contract change requests
- <CCR-... entries or "None">

## Unresolved issues / known limitations
- <honest list, with impact and suggested next step>

## Merge notes
- <ordering constraints, migrations, env vars, anything the integrator must know>
```

### 5.5 Final definition of done for the prototype (all workstreams)

- [ ] A new user can register, log in, log out on the public URL; protected routes reject anonymous users; user B cannot see user A's scans.
- [ ] A user can paste a snippet or upload `fixtures/sample-project` and get a terminal scan with a truthful status, summary and diagnostics.
- [ ] Python findings come from Bandit with deterministic explanations; JS/TS/C/C++ findings come from Semgrep OSS with original local rules (≥10, target 12–20) and CWE metadata.
- [ ] C/C++ functions produce valid CAG JSON graphs (all six edge kinds; `lite` fallback labelled) and are scored by the trained CPU GNN with attention weights and low/medium/high risk bands, or honestly marked skipped with `MODEL_UNAVAILABLE`.
- [ ] Findings, Functions and Graph Explorer (filters, inspector, attention focus, table fallback) and Report tab (JSON + printable HTML) are usable through the frontend.
- [ ] `/methodology` shows the real model card and rules summary, or an honest unavailable state.
- [ ] `docs/evaluation-report.md` and `model-card.json` contain real metrics from a real public dataset with a majority baseline, reproducible scripts and honest limitations.
- [ ] Deployment is free (HF CPU Space + Neon free Postgres), migration runs on start, `/api/v1/health` reports truthfully, and public smoke has been run or the missing user step is documented.
- [ ] No paid services, no code execution, no secrets committed, no invented metrics; README, architecture, demo script and handoffs complete; tag `prototype-v0.1` exists.

### 5.6 Explicitly deferred to the full project (not W0–W12)

Aligned with v0.4 Section 3: GitHub OAuth/repository import, ZIP upload (unless a W3 stretch completes and is tested), LLM-generated explanations, CodeBERT or other pretrained code models, dark mode, email verification/password reset, multi-worker/Redis/Celery job queue, server-side PDF generation, CWE-specific ML classification, pushing accuracy beyond the prototype GNN, broader language coverage beyond the Python SAST + JS/TS/C/C++ SAST subset and C/C++ CAG scope, and any paid hosting or paid API. Workstreams should not build these; they record good ideas in the handoff's "next steps" only.

