# Database contract — frozen by W0

Source of truth: `docs/workstreams.md` §2.4. Implemented in `backend/app/models.py` (SQLAlchemy
2.x typed style) and `backend/alembic/versions/0001_initial.py` (PostgreSQL).

## Enums

Native PostgreSQL enum types (values exactly as in `api.md`):

| PG type name | Values |
|---|---|
| `severity` | `critical`, `high`, `medium`, `low`, `info` |
| `confidence` | `high`, `medium`, `low` |
| `scan_status` | `queued`, `running`, `completed`, `partial`, `failed` |
| `source_kind` | `paste`, `files`, `zip` |
| `finding_source` | `bandit`, `semgrep` |
| `function_status` | `scored`, `skipped`, `failed` |
| `risk_band` | `low`, `medium`, `high` |

`scans.stage` and `scan_files.language` are **TEXT** columns (not native enums); API schemas
enforce `ScanStage` / `Language` values. `ScanStatus`, `SourceKind`, etc. not listed above as PG
types are still applied at the Pydantic layer.

## Tables (exact names and columns)

### `users`
| Column | Type | Constraints |
|---|---|---|
| `id` | UUID | PK |
| `email` | VARCHAR(320) | UNIQUE NOT NULL (stored lower-case) |
| `password_hash` | TEXT | NOT NULL |
| `display_name` | TEXT | NULL |
| `created_at` | TIMESTAMPTZ | NOT NULL, server default `now()` |

### `scans`
| Column | Type | Constraints |
|---|---|---|
| `id` | UUID | PK |
| `user_id` | UUID | FK → `users.id` ON DELETE CASCADE, NOT NULL |
| `status` | `scan_status` | NOT NULL |
| `stage` | TEXT | NULL |
| `progress` | SMALLINT | NOT NULL DEFAULT 0 |
| `source_kind` | `source_kind` | NOT NULL |
| `engine_version` | TEXT | NOT NULL |
| `model_version` | TEXT | NULL |
| `summary` | JSONB | NOT NULL DEFAULT `'{}'` (stores `ScanSummary`) |
| `error_message` | TEXT | NULL |
| `created_at` | TIMESTAMPTZ | NOT NULL, server default `now()` |
| `started_at` | TIMESTAMPTZ | NULL |
| `completed_at` | TIMESTAMPTZ | NULL |

Index: `ix_scans_user_id_created_at` on `(user_id, created_at DESC)`.

### `scan_files`
| Column | Type | Constraints |
|---|---|---|
| `id` | UUID | PK |
| `scan_id` | UUID | FK → `scans.id` ON DELETE CASCADE, NOT NULL |
| `filename` | TEXT | NOT NULL |
| `language` | TEXT | NOT NULL |
| `size_bytes` | INTEGER | NOT NULL |
| `content` | TEXT | NOT NULL |
| `sha256` | CHAR(64) | NOT NULL |
| `diagnostics` | JSONB | NOT NULL DEFAULT `'[]'` |

Unique: `(scan_id, filename)` (`uq_scan_files_scan_id_filename`).
Index: `ix_scan_files_scan_id` on `(scan_id)`.

### `findings`
| Column | Type | Constraints |
|---|---|---|
| `id` | UUID | PK |
| `scan_id` | UUID | FK → `scans.id` ON DELETE CASCADE, NOT NULL |
| `file_id` | UUID | FK → `scan_files.id` ON DELETE CASCADE, NOT NULL |
| `source` | `finding_source` | NOT NULL |
| `rule_id` | TEXT | NOT NULL |
| `title` | TEXT | NOT NULL |
| `message` | TEXT | NOT NULL |
| `explanation` | TEXT | NOT NULL |
| `remediation` | TEXT | NOT NULL |
| `cwe` | TEXT | NULL |
| `severity` | `severity` | NOT NULL |
| `confidence` | `confidence` | NULL |
| `start_line` | INTEGER | NULL |
| `end_line` | INTEGER | NULL |
| `start_col` | INTEGER | NULL |
| `end_col` | INTEGER | NULL |
| `evidence` | TEXT | NULL |
| `metadata` | JSONB | NOT NULL DEFAULT `'{}'` |

Index: `ix_findings_scan_id_severity_source` on `(scan_id, severity, source)`.

> ORM note: SQLAlchemy reserves the declarative attribute name `metadata`, so the mapped
> attribute is `Finding.metadata_` and is explicitly mapped to column name `metadata`. The
> database column is named `metadata` exactly as frozen.

### `function_analyses`
| Column | Type | Constraints |
|---|---|---|
| `id` | UUID | PK |
| `scan_id` | UUID | FK → `scans.id` ON DELETE CASCADE, NOT NULL |
| `file_id` | UUID | FK → `scan_files.id` ON DELETE CASCADE, NOT NULL |
| `function_name` | TEXT | NOT NULL |
| `start_line` | INTEGER | NOT NULL |
| `end_line` | INTEGER | NOT NULL |
| `status` | `function_status` | NOT NULL |
| `risk_probability` | DOUBLE PRECISION | NULL |
| `risk_band` | `risk_band` | NULL |
| `graph` | JSONB | NULL — `CagGraph` with per-node `attention` (number when scored, `null` when built without a model) |
| `top_nodes` | JSONB | NOT NULL DEFAULT `'[]'` — up to 10 `TopNode` objects |
| `diagnostics` | JSONB | NOT NULL DEFAULT `'[]'` |
| `model_version` | TEXT | NULL |

Index: `ix_function_analyses_scan_id_status` on `(scan_id, status)`.

Semantics: scores are never stored for skipped/failed functions; a failed function has
`graph=null`; a skipped function may carry its graph when the skip reason is `MODEL_UNAVAILABLE`.
Ingestion order (insert parent rows before children) matters for FK constraints.

## Migration

- Single initial migration: `backend/alembic/versions/0001_initial.py` (`revision = "0001_initial"`).
- It creates the seven enum types explicitly, then the tables, indexes and constraints, and its
  `downgrade()` drops indexes/tables and the enum types.
- `alembic/env.py` resolves the URL from `DATABASE_URL` (settings / environment) with the dev
  default from §2.6; offline mode (`alembic upgrade head --sql`) emits DDL without a database.
- Running `alembic upgrade head` / `downgrade base` requires PostgreSQL (not available in the W0
  environment; not run — see `docs/handoffs/W0.md`).
