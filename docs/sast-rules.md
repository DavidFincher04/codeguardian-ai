# SAST Rules and Deterministic Explanations (W4)

CodeGuardian AI runs two local scanners through `app.analysis.sast.run_sast`:

- **Bandit** (Python only) with the standard Bandit test set.
- **Semgrep OSS** (JavaScript, TypeScript, C, C++) using the original local
  rules bundled under `backend/rules/semgrep/`. Semgrep is invoked with
  `--config <rules dir> --json --metrics=off --disable-version-check`, so no
  registry rules or network configuration are fetched.

Every bundled rule has:

- metadata: `category: security`, one `cwe` string, `confidence`, `title`, and
  `references`;
- an explanation entry in `backend/rules/explanations/index.json`;
- a fixture pair under `backend/rules/fixtures/<rule-id>/`:
  `vulnerable.<ext>` (must report at least one finding) and `safe.<ext>` (must
  report zero findings).

## Severity and confidence mapping

| Tool | Tool value | Normalised `severity` |
|---|---|---|
| Bandit | `HIGH` | `high` |
| Bandit | `MEDIUM` | `medium` |
| Bandit | `LOW` | `low` |
| Semgrep | `CRITICAL` | `critical` |
| Semgrep | `ERROR` | `high` |
| Semgrep | `WARNING` | `medium` |
| Semgrep | `INFO` | `low` |

- Unknown Bandit or Semgrep severities fall back to `low`.
- Bandit confidence: `HIGH/MEDIUM/LOW` → `high/medium/low` (other values →
  `None`).
- Semgrep confidence comes from rule metadata (`confidence`); unknown values
  or omission map to `None`.
- `cwe` is taken only from Semgrep rule metadata or Bandit's `issue_cwe.id`
  (`CWE-<n>`); it is never inferred from the rule id or message.
- Evidence is the original source line(s) with leading whitespace preserved and
  no line-number prefix, truncated to approximately 400 characters. Text is
  kept as plain text (never rendered as HTML).

## Bundled Semgrep rules (18)

### JavaScript / TypeScript

#### `cg.js.eval` — Dynamic code execution via eval

- **CWE:** CWE-95
- **Severity:** `ERROR` → `high`; **confidence:** high
- **Detects:** calls to `eval(...)` with a non-literal argument.
- **Known false positives:** deliberately executing a trusted, internally
  generated string; code that validates and sandboxes input before calling
  `eval`.
- **Safe fixture:** `backend/rules/fixtures/cg.js.eval/safe.js` (uses
  `JSON.parse`).

#### `cg.js.new-function` — Runtime code construction with new Function

- **CWE:** CWE-95
- **Severity:** `ERROR` → `high`; **confidence:** high
- **Detects:** `new Function(...)` where the body is built dynamically (a
  literal-only function body is excluded).
- **Known false positives:** dynamically constructed functions whose inputs
  are fixed constants not representable as a single literal.
- **Safe fixture:** `backend/rules/fixtures/cg.js.new-function/safe.js` (fixed
  literal function body).

#### `cg.js.child-process-dynamic` — Dynamic command execution via child_process

- **CWE:** CWE-78
- **Severity:** `ERROR` → `high`; **confidence:** medium
- **Detects:** `child_process` calls such as `exec`/`execSync` receiving a
  non-literal command, and `spawn`/`execFile` with a non-literal executable or
  shell-enabled dynamic invocation.
- **Known false positives:** commands assembled from constants at runtime
  through variables; callers that validate against a strict allowlist before
  the call.
- **Safe fixture:** `backend/rules/fixtures/cg.js.child-process-dynamic/safe.js`
  (uses `execFile` with a fixed binary and argument array).

#### `cg.js.dom-innerhtml` — Untrusted HTML assigned via innerHTML or outerHTML

- **CWE:** CWE-79
- **Severity:** `WARNING` → `medium`; **confidence:** medium
- **Detects:** assignment of a non-literal value to `.innerHTML` or
  `.outerHTML`.
- **Known false positives:** values that are sanitized with a vetted HTML
  sanitizer immediately before assignment; trusted static strings passed
  through variables.
- **Safe fixture:** `backend/rules/fixtures/cg.js.dom-innerhtml/safe.js` (uses
  `textContent` and a literal HTML string).

#### `cg.js.document-write` — Untrusted HTML written via document.write

- **CWE:** CWE-79
- **Severity:** `WARNING` → `medium`; **confidence:** medium
- **Detects:** `document.write(...)` or `document.writeln(...)` with a
  non-literal argument.
- **Known false positives:** sanitized markup; dynamically selected content
  from a fixed trusted template.
- **Safe fixture:** `backend/rules/fixtures/cg.js.document-write/safe.js`
  (writes a fixed markup literal).

#### `cg.js.weak-hash` — Weak hash algorithm (MD5 or SHA-1)

- **CWE:** CWE-328
- **Severity:** `WARNING` → `medium`; **confidence:** high
- **Detects:** `crypto.createHash("md5")` or `crypto.createHash("sha1")`
  (case-insensitive).
- **Known false positives:** non-security checksums where collision resistance
  is not required (for example cache keys or deduplication of trusted files).
- **Safe fixture:** `backend/rules/fixtures/cg.js.weak-hash/safe.js` (uses
  `sha256`).

#### `cg.js.hardcoded-secret` — Hardcoded secret in source code

- **CWE:** CWE-798
- **Severity:** `WARNING` → `medium`; **confidence:** medium
- **Detects:** secret-like variable/property names (`secret`, `password`,
  `token`, `api_key`, `apikey`, `private_key`, `access_key`, and similar)
  assigned a string literal.
- **Known false positives:** placeholder or example values in tests and
  documentation; names that match but hold non-sensitive values.
- **Safe fixture:** `backend/rules/fixtures/cg.js.hardcoded-secret/safe.js`
  (reads the value from `process.env`).

#### `cg.js.tls-reject-unauthorized` — TLS certificate validation disabled

- **CWE:** CWE-295
- **Severity:** `ERROR` → `high`; **confidence:** high
- **Detects:** `rejectUnauthorized: false` in TLS/HTTPS options and
  `NODE_TLS_REJECT_UNAUTHORIZED = "0"`/`0`.
- **Known false positives:** none expected in production code; local test
  harnesses that intentionally disable verification against localhost.
- **Safe fixture:** `backend/rules/fixtures/cg.js.tls-reject-unauthorized/safe.js`
  (`rejectUnauthorized: true`).

#### `cg.ts.dangerously-set-inner-html` — Unsanitized HTML via dangerouslySetInnerHTML

- **CWE:** CWE-79
- **Severity:** `WARNING` → `medium`; **confidence:** medium
- **Detects:** JSX `dangerouslySetInnerHTML={{ __html: <non-literal> }}` where
  the value is not a string literal.
- **Known false positives:** content sanitized with a vetted sanitizer before
  being passed; trusted static markup passed through a variable.
- **Safe fixture:** `backend/rules/fixtures/cg.ts.dangerously-set-inner-html/safe.tsx`
  (renders the value as JSX text so React escapes it).

### C / C++

#### `cg.c.gets` — Unbounded input with gets()

- **CWE:** CWE-120
- **Severity:** `ERROR` → `high`; **confidence:** high
- **Detects:** calls to `gets(...)`.
- **Known false positives:** none expected; the function is inherently
  unbounded and removed from modern C standards.
- **Safe fixture:** `backend/rules/fixtures/cg.c.gets/safe.c` (uses `fgets`
  with `sizeof(buf)`).

#### `cg.c.strcpy` — Unbounded string copy with strcpy()

- **CWE:** CWE-120
- **Severity:** `ERROR` → `high`; **confidence:** high
- **Detects:** calls to `strcpy(dst, src)`.
- **Known false positives:** cases where the destination is provably at least
  as large as the source; calls to bounded wrappers are not matched.
- **Safe fixture:** `backend/rules/fixtures/cg.c.strcpy/safe.c` (`strncpy`
  with explicit bounds and null terminator).

#### `cg.c.strcat` — Unbounded string concatenation with strcat()

- **CWE:** CWE-120
- **Severity:** `ERROR` → `high`; **confidence:** high
- **Detects:** calls to `strcat(dst, src)`.
- **Known false positives:** destination capacity verified by surrounding
  invariants not visible to the pattern; bounded appends are not matched.
- **Safe fixture:** `backend/rules/fixtures/cg.c.strcat/safe.c` (checks
  remaining capacity and uses `strncat`).

#### `cg.c.sprintf` — Unbounded formatted write with sprintf()

- **CWE:** CWE-120
- **Severity:** `ERROR` → `high`; **confidence:** high
- **Detects:** calls to `sprintf(...)`/`vsprintf(...)`.
- **Known false positives:** destination provably large enough for the
  formatted result; bounded `snprintf` calls are not matched.
- **Safe fixture:** `backend/rules/fixtures/cg.c.sprintf/safe.c` (uses
  `snprintf` with the buffer capacity).

#### `cg.c.scanf` — Risky scanf family input

- **CWE:** CWE-120
- **Severity:** `WARNING` → `medium`; **confidence:** medium
- **Detects:** `scanf`/`fscanf`/`sscanf` calls whose format string contains
  conversions such as `%s` without an explicit maximum field width.
- **Known false positives:** formats whose field widths are defined through a
  macro; scans into destinations proven large enough.
- **Safe fixture:** `backend/rules/fixtures/cg.c.scanf/safe.c` (uses `fgets`
  and parses separately).

#### `cg.c.system` — Shell command execution with system()

- **CWE:** CWE-78
- **Severity:** `ERROR` → `high`; **confidence:** medium
- **Detects:** `system(...)` calls with a non-literal command argument.
- **Known false positives:** commands built from constants held in variables;
  values validated against a strict allowlist before the call.
- **Safe fixture:** `backend/rules/fixtures/cg.c.system/safe.c` (fixed command
  string literal).

#### `cg.c.popen` — Shell command execution with popen()

- **CWE:** CWE-78
- **Severity:** `ERROR` → `high`; **confidence:** medium
- **Detects:** `popen(...)` calls with a non-literal command argument.
- **Known false positives:** commands built from constants held in variables;
  values validated against a strict allowlist before the call.
- **Safe fixture:** `backend/rules/fixtures/cg.c.popen/safe.c` (fixed command
  string literal).

#### `cg.c.format-string` — Non-literal format string

- **CWE:** CWE-134
- **Severity:** `ERROR` → `high`; **confidence:** medium
- **Detects:** `printf`, `fprintf` or `syslog` called with a non-literal format
  string (an identifier rather than a string literal).
- **Known false positives:** format strings assembled from trusted constant
  fragments; wrappers that validate the format before forwarding it.
- **Safe fixture:** `backend/rules/fixtures/cg.c.format-string/safe.c`
  (`printf("%s", user_input)`).

#### `cg.c.hardcoded-secret` — Hardcoded secret in C or C++ source

- **CWE:** CWE-798
- **Severity:** `WARNING` → `medium`; **confidence:** medium
- **Detects:** secret-like macros or string variables initialized with a
  string literal.
- **Known false positives:** placeholder or test values; names that match but
  hold non-sensitive constants.
- **Safe fixture:** `backend/rules/fixtures/cg.c.hardcoded-secret/safe.c`
  (reads the value with `getenv`).

## Bandit (Python)

Bandit's standard tests are used as shipped; no local Python rules are added.
Explanations cover the common expected tests (`B101`–`B703`, including
`B105`/`B106` hardcoded passwords, `B301`/`B403`/`B404` imports, `B307` eval,
`B324` weak hash, `B602` subprocess shell injection and `B608` SQL
construction). The explanation index also contains an entry for every bundled
Semgrep rule id. Unknown Bandit test ids receive a generic explanation that
quotes the original tool message.

Bandit findings keep `rule_id` as the Bandit test id (for example `B602`),
`source = "bandit"`, CWE from `issue_cwe.id` when present, and evidence from
the staged source line (falling back to Bandit's `code` field).
