# API contract (v1) — frozen by W0

Source of truth: `docs/workstreams.md` §2.2–2.3. Code: Pydantic models in `backend/app/schemas/`,
TypeScript types in `frontend/src/lib/api/types.ts`. If this summary and the workstreams
document disagree, `docs/workstreams.md` governs. Changes require a contract change request
(CCR) in a workstream handoff and are applied only by W12.

## Conventions (§2.2)

- Base URL `/api/v1`; JSON UTF-8; IDs are UUID strings; timestamps are ISO-8601 UTC with `Z`;
  field names are `snake_case` in JSON and TypeScript.
- **Error envelope** for every non-2xx JSON response:

  ```json
  { "error": { "code": "VALIDATION_ERROR", "message": "Human readable", "details": {} } }
  ```

  `details` is an object or `null`. Stable codes: `VALIDATION_ERROR` (422), `UNAUTHENTICATED`
  (401), `INVALID_CREDENTIALS` (401), `EMAIL_TAKEN` (409), `FORBIDDEN` (403), `NOT_FOUND`
  (404), `RATE_LIMITED` (429), `CONFLICT` (409), `SCAN_NOT_READY` (409), `PAYLOAD_TOO_LARGE`
  (413), `TOO_MANY_FILES` (422), `UNSUPPORTED_FILE` (422), `BINARY_FILE` (422),
  `NO_SUPPORTED_FILES` (422), `EMPTY_SCAN` (422), `DUPLICATE_FILENAME` (422), `ZIP_UNSAFE`
  (422), `ZIP_UNSUPPORTED` (422), `INTERNAL_ERROR` (500). W0 placeholder routes use
  `NOT_IMPLEMENTED` (501), which is placeholder-only.
- **Ownership:** every scan-scoped route resolves the scan with `user_id = current_user.id`;
  missing and not-owned both return `404 NOT_FOUND`. W2 exposes
  `get_owned_scan(db, scan_id, user) -> Scan` in `app/services/ownership.py`; W3/W7 use it.
- **Auth cookie:** `cg_session`; JWT HS256 with claims `sub`, `iat`, `exp`; lifetime
  `SESSION_TTL_HOURS` (168); flags `HttpOnly`, `SameSite=Lax`, `Path=/`, `Secure` when
  `COOKIE_SECURE=true` (`ENV=production`). No tokens in response bodies or localStorage.
  Argon2id password hashes; password length 8–128; email trimmed/lower-cased. Register sets
  the cookie.
- **Pagination:** `limit` default 20 max 100, `offset` default 0; response
  `{ "items": [...], "total": n, "limit": n, "offset": n }` (`Page<T>`).
- **Rate limiting:** in-memory per-IP sliding window for `/auth/login`, `/auth/register`,
  `POST /scans`; `429 RATE_LIMITED`; tests can disable/reset via settings.
- **Logging:** structured with request id; never log passwords, cookies, tokens, full source
  or secrets; stack traces server-side only.

## Enums (§2.2, identical in SQLAlchemy, Pydantic, TypeScript)

| Enum | Values |
|---|---|
| `Severity` | `critical \| high \| medium \| low \| info` |
| `Confidence` | `high \| medium \| low` |
| `ScanStatus` | `queued \| running \| completed \| partial \| failed` |
| `SourceKind` | `paste \| files \| zip` |
| `ScanStage` | `queued \| detecting \| sast \| cag \| scoring \| summarizing \| done \| failed` |
| `FindingSource` | `bandit \| semgrep` |
| `FunctionStatus` | `scored \| skipped \| failed` |
| `RiskBand` | `low \| medium \| high` |
| `GraphMode` | `full \| lite` |
| `NodeKind` | `entry \| exit \| declaration \| assignment \| call \| if \| loop \| switch \| return \| jump \| block-other \| expression-other` |
| `EdgeType` | `ast \| cfg \| control \| data \| dom \| postdom` |
| `Language` | `python \| javascript \| typescript \| c \| cpp` (`.h` → `c`; `.hpp` → `cpp`; JSX → `javascript`; TSX → `typescript`) |

Diagnostic severity literal: `"info" | "warning" | "error"`.

## Auth — owner W2

| Method | Path | Auth | Request | Success |
|---|---|---|---|---|
| POST | `/auth/register` | No | `RegisterRequest` | `201 User` + sets cookie |
| POST | `/auth/login` | No | `LoginRequest` | `200 User` + sets cookie |
| POST | `/auth/logout` | Yes | — | `204`, clears cookie |
| GET | `/auth/me` | Yes | — | `200 User` |

`User { id, email, display_name: string|null, created_at }`;
`RegisterRequest { email, password, display_name?: string|null }`;
`LoginRequest { email, password }`.

## Scans — owner W3

`POST /scans` accepts **multipart/form-data only**:

- `mode=paste`: fields `filename`, `content`; one file; empty → `422 EMPTY_SCAN`.
- `mode=files`: repeated `files` parts; 1–20 files; total decoded text ≤ 1,048,576 bytes;
  base-name-only filenames; duplicates → `422 DUPLICATE_FILENAME`; over limits →
  `413 PAYLOAD_TOO_LARGE` or `422 TOO_MANY_FILES`.
- `mode=zip`: reserved; if not implemented → `422 ZIP_UNSUPPORTED`.

Accepted extensions: `.py → python`; `.js/.jsx → javascript`; `.ts/.tsx → typescript`;
`.c/.h → c`; `.cpp/.cc/.cxx/.hpp → cpp`. Unsupported/binary files are skipped with diagnostics
(`UNSUPPORTED_FILE`, `BINARY_FILE`) if at least one valid file remains, otherwise `422`.
Contents decoded UTF-8 with `errors="replace"` only after rejecting NUL bytes.

Success: **`202 Accepted`** with `ScanAccepted` and `Location: /api/v1/scans/{id}`; committed and
enqueued before returning.

| Method | Path | Auth | Query / body | Success |
|---|---|---|---|---|
| GET | `/scans` | Yes | `status?`, `language?`, `limit`, `offset`; newest first | `200 Page<ScanListItem>` |
| GET | `/scans/{id}` | Yes | — | `200 ScanDetail` |
| DELETE | `/scans/{id}` | Yes | — | `204`; cascades files, findings, functions |
| GET | `/scans/{id}/files` | Yes | — | `200 ScanFileList` (`{ items: ScanFile[] }`, contents included) |

Types: see `types.ts` (`Diagnostic`, `ScanSummary`, `ScanListItem`, `ScanFileInfo`,
`ScanDetail`, `ScanFile`, `ScanAccepted`, `ScanFileList`).

Progress is 0–100: 5 start, 20 after detection, 50 after SAST, 70 after CAG, 90 after scoring,
100 terminal. `stage` walks `queued → detecting → sast → cag → scoring → summarizing → done`
(or `failed`). Terminal statuses: `completed`, `partial`, `failed`. Polling interval 2 s.
`summary` is always present (zero-filled before completion) and rewritten at terminal status.
`error_message` is short and user-safe, only for `failed`; details live in `summary.diagnostics`.

**Terminal status rule (W3):** `failed` only when no analysis layer produced usable output or an
unhandled worker exception occurred before any output. `partial` when at least one usable output
exists and there is at least one warning/error diagnostic, skipped/failed file or function,
capped findings, or unavailable model. `completed` when all requested layers ran with no
`warning`/`error` diagnostics. Zero findings from a successful tool is still `completed`.

## Results — owner W7

| Method | Path | Auth | Query | Success |
|---|---|---|---|---|
| GET | `/scans/{id}/findings` | Yes | `severity?`, `source?`, `language?`, `cwe?`, `file_id?`, `limit`, `offset` | `200 Page<Finding>` |
| GET | `/scans/{id}/functions` | Yes | — | `200 FunctionList` (`{ items: FunctionSummary[]; total: number }`) |
| GET | `/scans/{id}/functions/{fid}/graph` | Yes | — | `200 FunctionGraph` |
| GET | `/scans/{id}/report` | Yes | `format=json` (default) or `html` | `200 ScanReport` JSON or HTML |
| GET | `/analytics/summary` | Yes | — | `200 AnalyticsSummary` |
| GET | `/meta/model-card` | No | — | `200 ModelCardResponse` |

- Findings ordered by severity (critical → info), `start_line` asc, filename.
- Functions returned by `/functions` ordered by `start_line`, then filename; never include graph
  JSON.
- `/report` returns `409 SCAN_NOT_READY` while `queued`/`running`; JSON has
  `Content-Disposition: attachment; filename="codeguardian-scan-{id}.json"`; HTML is `inline`
  with `text/html; charset=utf-8`.
- `ModelCard` is returned unchanged from `ml/artifacts/cag-gnn-v1/model-card.json`; missing
  artifact/card → `available=false`, `model_card=null`, still `200`.
- `/analytics/summary` is user-scoped and includes up to 5 `recent_scans`.

## Health — owner W1

`GET /health` (no auth) returns `200` even when degraded:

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

`status=ok` only when all five checks are ok. W0 placeholder returns all `ok:false` with
`detail:"not implemented"` (worker: `ok:false, queue_depth:0, active_scan_id:null`) and
`status:"degraded"`.

## JSON report — owner W7

`ScanReport { report_version: "1.0"; generated_at; scan; scope; summary; findings; functions;
methodology }` — exact shape in `types.ts` and §2.3 of `docs/workstreams.md`. The JSON report
carries the same data as the HTML report.

## Frontend routes and module boundaries

Routes: `/` landing, `/login`, `/register`, `/app` dashboard, `/app/scan/new`,
`/app/scans/:id` workspace, `/app/scans/:id/graph` Graph Explorer, `/methodology` public.
`/app/**` requires a logged-in user (`/auth/me`; on 401 redirect to `/login` preserving the
intended path).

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

Named exports only (no default exports). W8 adds the `@/` alias; W0 placeholders use relative
imports.
