# W0 decisions and clarifications

Decisions taken while freezing the contracts in `docs/workstreams.md` Part 2. Each is the most
faithful reading of Part 2; none changes an endpoint, field name, enum value or table/column
name. Later workstreams must follow these unless W12 approves a change.

## D-01 — Identifier and timestamp representation in Pydantic

- ID fields in API schemas are `str` (UUID strings per §2.2), matching the TypeScript `string`
  type. Enforcing UUID syntax on path/body inputs is left to services/DB; DB columns are UUID.
- Timestamps are parsed as timezone-aware `datetime` (`UtcDatetime` annotated type in
  `app/schemas/common.py`) and serialized as ISO-8601 UTC with a `Z` suffix, e.g.
  `2026-12-27T10:00:00Z`. Naive datetimes are treated as UTC.

## D-02 — Unknown fields are ignored; `"fixture": true` marker

- Pydantic models use the default `extra="ignore"` so adding optional JSON fields stays
  backward compatible (§4.3).
- `fixtures/sample-model-card.json` is a valid `ModelCard` plus the required top-level
  `"fixture": true` marker, which is not a `ModelCard` field (W6's real card never carries it).
  The smoke test validates the fixture against `ModelCard` and separately asserts the raw
  `fixture` marker is `True`. `sample-report.json` embeds the same fixture model card.

## D-03 — Named helper models for inline object shapes

The workstreams document writes three shapes inline in TypeScript. To keep Pydantic and
TypeScript structurally identical they are named in both:

| Name | Shape | Used by |
|---|---|---|
| `CweCount` | `{ cwe: string; count: number }` | `ScanSummary.top_cwes`, `AnalyticsSummary.top_cwes` |
| `ScanFileList` | `{ items: ScanFile[] }` | `GET /scans/{id}/files` |
| `FunctionList` | `{ items: FunctionSummary[]; total: number }` | `GET /scans/{id}/functions` |

Additional named models mirror inline nested objects in `HealthResponse`, `ScanReport` and
`ModelCard` (`HealthChecks`, `ReportScan`, `ReportScope`, `ReportLimits`, `ReportMethodology`,
`ModelCardDataset`, `ModelCardGraph`, `ModelCardTraining`, `ModelCardEvaluation`,
`ModelCardCitation`, `DatasetCounts`, `EvaluationMetrics`, `ConfusionMatrix`,
`BaselineMajority`, `AblationAstOnly`, `RulesSummary`, `ErrorDetail`). Their JSON field names
are exactly those shown in §2.3/§2.5.

## D-04 — Zero-filled enum maps are enforced

`ScanSummary.findings_by_severity` (all 5 keys), `ScanSummary.findings_by_source` (both keys),
`ScanSummary.functions_by_band` (all 3 keys) and `GraphStats.edge_counts` (all 6 keys) are
documented as zero-filled complete maps, so Pydantic validators reject payloads missing any
enum key. `findings_by_language` (and `AnalyticsSummary.findings_by_language`) remain partial
maps as specified.

## D-05 — `findings.metadata` ORM attribute name

SQLAlchemy's declarative base reserves the attribute name `metadata`. The ORM attribute is
`Finding.metadata_` and is mapped explicitly to column name `metadata`, so the database column
stays exactly `metadata` as required by §2.4. Services export API payloads via Pydantic
`Finding`, never by serializing the ORM object directly.

## D-06 — Native enum types and TEXT columns in SQLAlchemy

- The seven native PG enums are declared as `postgresql.ENUM` with explicit value lists and
  names: `severity`, `confidence`, `scan_status`, `source_kind`, `finding_source`,
  `function_status`, `risk_band`.
- `scans.stage` and `scan_files.language` are `TEXT` (no PG enum), per §2.4; the ORM types them
  as `str | None` / `str`.
- `created_at` columns use `server_default=now()`; `progress` defaults to `0`; JSONB columns
  default to `'{}'::jsonb` / `'[]'::jsonb` as specified.
- `scans(user_id, created_at DESC)` is created as a descending index
  (`ix_scans_user_id_created_at`); the migration emits it with explicit SQL so the offline
  `--sql` output shows `DESC`.

## D-07 — Alembic offline mode and URL resolution

- `alembic/env.py` resolves the URL in this order: `DATABASE_URL` environment variable,
  `alembic.ini` `sqlalchemy.url` (which holds the §2.6 dev default). It does not require the
  `Settings` object to be importable, though the default is identical.
- In offline mode (`alembic upgrade head --sql`) no engine or connection is created; enum types
  are created with explicit `CREATE TYPE` statements and columns reference them with
  `create_type=False`, then the migration drops them with `DROP TYPE` on downgrade.
- A live PostgreSQL server was not available in the W0 environment, so online
  `upgrade head` / `downgrade base` were not executed (documented in the handoff).

## D-08 — Settings path resolution

`app/core/config.py` loads `.env` from the current working directory with the §2.6 names
(case-insensitive) and resolves the relative path defaults (`FRONTEND_DIST_DIR`,
`MODEL_ARTIFACT_DIR`, `SEMGREP_RULES_DIR`, `EXPLANATIONS_DIR`) against the `backend/` directory
(`backend/app/../..`), matching "resolve against the `backend/` directory when running locally".
Absolute values are used as-is. `ENV=production` does not mutate `COOKIE_SECURE` in W0's stub;
W2 must force secure cookies in production per §2.2/§2.6.

## D-09 — Placeholder-only `NOT_IMPLEMENTED` envelope

W0 placeholder routers raise HTTP `501` with the standard error envelope
`{"error":{"code":"NOT_IMPLEMENTED","message":"Not implemented yet","details":null}}`.
`NOT_IMPLEMENTED` is not part of the stable production code list in §2.2 and must disappear as
each owner replaces its placeholder routes. Unknown `/api/v1/*` paths return `404 NOT_FOUND` in
the same envelope.

## D-10 — Fixture shapes and coherence

- `fixtures/sample-graph.json` is a `FunctionGraph` (the API response of
  `GET /scans/{id}/functions/{fid}/graph`): `{ "function": FunctionSummary, "graph": CagGraph }`.
  Its graph has 13 nodes covering **all 12** `NodeKind` values and edges of **all 6** `EdgeType`
  values; attention weights sum to 1.0 and `stats` match the node/edge arrays.
- `fixtures/sample-findings.json` is `Page<Finding>` with 9 findings; `sample-functions.json` is
  `FunctionList` (5 functions: 4 scored across the low, medium and high bands, 1 skipped due to
  `UNSUPPORTED_CONSTRUCT` goto); `sample-analytics.json` is a coherent `AnalyticsSummary` for
  the single sample scan; `sample-scan-detail.json` lists the 5 sample-project files with their
  real byte sizes and SHA-256 hashes.
- The fixture model card contains deliberately fake numbers (`accuracy 0.1234`, etc.) and the
  `"fixture": true` marker; no fixture metric may be quoted as a real result.

## D-11 — Toolchain versions used for verification

The plan targets Python 3.12 and Node 20. The W0 machine had only Python 3.14 preinstalled, so W0
provisioned a uv-managed **CPython 3.12.13** for `backend/.venv` (`requires-python >=3.12`) using
**uv 0.11.21**, and used the installed **Node v26.13.1 / npm 12.0.1** (manifest `engines` says
`>=20`, so Node 20 and 22 remain supported). `alembic.ini` has no hard dependency on a specific
Python minor. See `docs/handoffs/W0.md` for exact versions and command output.

## D-12 — Backend package layout and migrations

- `backend/pyproject.toml` discovers packages `app*`; dependencies are group-pinned to
  majors compatible with Python 3.12. Dev extras (`pytest`, `pytest-cov`, `httpx`) are installed
  with `pip install -e ".[dev]"`.
- Alembic revision id is `0001_initial`; `script_location = alembic` relative to `backend/`.
- `ml/artifacts/cag-gnn-v1/` is intentionally not ignored by `.gitignore`; `*.pt` files are
  ignored everywhere except under `ml/artifacts/**`.

## D-13 — Frontend placeholder tooling

- `tsconfig.json` extends `tsconfig.app.json` (strict) so `tsc -p` works without composite
  project references; `tsconfig.node.json` type-checks `vite.config.ts`. W8 owns and may
  restructure these files while keeping them strict.
- Vitest config lives in `vite.config.ts` (`environment: "jsdom"`, `globals: true`, setup file
  `src/test/setup.ts`, `watch: false`). The `test` script is plain `vitest`, so the frozen
  checkpoint command `npm test -- --run` resolves to `vitest --run` without duplicating the
  flag (Vitest rejects `--run --run`), and plain `npm test` also runs once and exits because
  `watch: false` is set in the config. `resolveJsonModule` is enabled in `tsconfig.app.json` so
  `src/test/fixtures.test.ts` can type-check every JSON fixture against `types.ts`.
- `package.json` scripts: `dev`, `build` (`tsc -p tsconfig.app.json --noEmit && vite build`),
  `preview`, `test`, `typecheck`.

## D-14 — `LoginRequest` is intentionally unconstrained

`LoginRequest` (`POST /auth/login`) declares `email: str` and `password: str` with **no** format
or length constraints (and therefore no Pydantic coercion/validation that could reject a short
or malformed password). Bad or short passwords must reach the credential check and return
`401 INVALID_CREDENTIALS` (with the uniform message for unknown email and wrong password), not
`422 VALIDATION_ERROR`. `RegisterRequest` keeps its documented email/password constraints.
This is intentional and frozen in `app/schemas/auth.py`; W2 must not add constraints to
`LoginRequest` without a W12 contract change.

## D-15 — Fixture status, ordering and totals

- The sample scan has `status: "partial"`, `stage: "done"`, `progress: 100`, and an empty
  `summary.diagnostics` list; it is partial because one function (`cleanup_example`) is
  `skipped` with its own `UNSUPPORTED_CONSTRUCT` warning diagnostic. This follows the §2.3
  terminal-status rule (usable output plus a skipped function ⇒ `partial`). The skipped
  function carries the only warning; no scan-level warning duplicates it.
- `sample-functions.json` items are ordered by `start_line`, then filename: `copy_name` (8),
  `format_path` (16), `count_down` (27), `classify_buffer` (30), `cleanup_example` (59), per
  §2.3. It is a 5-function representative list, not every function present in the sample C
  files (`buffer.c` also defines `read_line` and `weight`, which are omitted from the fixture).
- `sample-findings.json` uses `limit: 20, offset: 0, total: 9`; items are ordered by severity
  rank (critical→info), then `start_line`, then filename. `top_cwes` contains all 7 non-null
  CWE counts sorted by count descending then CWE ascending: `CWE-79`, `CWE-95`, `CWE-327`,
  `CWE-328`, `CWE-502`, `CWE-78`, `CWE-798`.
- Fixture `builder_version` values are `"1.0.0"` (the target contract value in §2.5) while the
  W0 CAG stub exports placeholder `CAG_BUILDER_VERSION = "0.0.0"` until W5 implements it, as
  recorded in `docs/contracts/analyzers-and-ml.md`. The fixtures are illustrative, not output
  of the W0 stubs or of real analyzers.

## W12 — CCR dispositions and integration decisions

Decisions taken during W12 integration after reading every W0–W11 handoff. None of these
changes a frozen JSON shape, endpoint, enum, table/column or manifest, so no Pydantic schema,
TypeScript type, migration, fixture or package manifest was edited. The frozen-path diff
against `foundation-v0` is empty.

### CCR-W2-1 — HTTP 405 uses `VALIDATION_ERROR` (accepted)

- W2 maps `405 Method Not Allowed` to `VALIDATION_ERROR` with `details: {"detail": "Method Not Allowed"}`
  instead of adding a new stable code, so the W0 smoke test
  `test_method_not_allowed_uses_error_envelope` keeps passing. The API contract's stable-code
  list is unchanged. Clients can still distinguish a 405 by the HTTP status line.
- Workaround/limitation: a 405 body alone is indistinguishable from a 422 by `code`; consumers
  should branch on the HTTP status. Revisit only if a future API version adds
  `METHOD_NOT_ALLOWED`.

### CCR-W2-2 — optional `TEST_DATABASE_URL` setting (accepted, test-only)

- `Settings.test_database_url` exists so the backend tests can discover the dedicated test
  database without a second config path. It is unused by application code, is not listed in
  `.env.example`, and is not part of the public runtime configuration. Documented as
  test-only in the README environment table.

### CCR-W4-1 — empty-input `run_sast([])` (accepted; smoke test updated)

- `run_sast([])` returns `findings=[]`, `diagnostics=[]`, `tools={}`, `findings_capped=False`:
  tools appear in `SastOutcome.tools` only when actually invoked, and no scan work runs
  without supported files. This is the W4 contract reading in
  `docs/contracts/analyzers-and-ml.md`.
- The frozen W0 smoke test was updated in coordinator commit `86d72ea`
  (`test_analysis_facades_are_real_and_empty_artifact_reports_unavailable`) to assert this
  behaviour instead of the W0 stub's two `TOOL_MISSING` diagnostics.

### CCR-W5-1 — `CAG_BUILDER_VERSION == "1.0.0"` (accepted; smoke test updated)

- W5 exports the real builder version `"1.0.0"`, matching the contract and the fixtures. The
  frozen W0 smoke test was updated in coordinator commit `d83594d` to assert `"1.0.0"` on
  both the graph/model-card and the module constant.

### W7 placeholder smoke cleanup (accepted; smoke test updated)

- Commit `6ce164e` removed the six W7 routes from the W0
  `test_placeholder_routes_return_501_not_implemented_envelope` list now that they return real
  responses. No contract change.

### Deferred requests (not contract changes)

- **W9 findings deep link beyond the first 100 findings** — deferred. `?finding=<id>` falls
  back to a `{limit: 100, offset: 0}` page; a finding outside that window shows "Finding not
  available". A single-finding endpoint would be a new API contract and is left for the full
  project. Impact: deep links to findings past the first 100 are not supported.
- **W9 findings filter/pagination URL persistence** — deferred. Only `tab` and `finding` are
  URL-persisted; filters and pagination are component-local. Matches the frozen W9
  requirement; shareable filtered URLs are a full-project improvement.
- **W1/W6 Docker Spaces on Hugging Face** — Docker Spaces on personal free accounts are paid
  as of 2026-12-28 (see `docs/deploy-free.md`). Not a contract change: the zero-budget
  fallback is local Docker Compose (or uvicorn + Postgres) with an optional Cloudflare Quick
  Tunnel for a public URL. No paid plan is used or required.
- **W6 model quality** — the held-out test metrics are near random (ROC-AUC 0.5311, accuracy
  0.4422 below the 0.5589 majority baseline). Metrics are unchanged; UI, reports and docs
  disclose this explicitly and present the CAG-GNN as a demonstration risk signal, not a
  working vulnerability detector.
