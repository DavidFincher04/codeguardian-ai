# Frontend contract — frozen by W0

Source of truth: `docs/workstreams.md` §2.7 and §2.3 (routes/module boundaries).

## Stack

React 18 + TypeScript, Vite 5, React Router 6, TanStack Query 5; CodeMirror 6
(`codemirror`, `@codemirror/lang-{python,javascript,cpp,html,css,json}`, `@codemirror/view`,
`@codemirror/state`, `@uiw/react-codemirror`) for the code viewer; Cytoscape.js for graphs.
Plain CSS with CSS Modules + CSS custom properties — no Tailwind, no large component library.
Manifest: `frontend/package.json` + `package-lock.json` (frozen; Node >= 20).

## Path alias

`@/` → `frontend/src/` is added by **W8** in `vite.config.ts` and the tsconfig. W0 placeholders
use relative imports only.

## Module ownership and boundaries

- **W0 (frozen):** `src/lib/api/types.ts`, `package.json`, `package-lock.json`.
- **W8:** `src/main.tsx`, `src/app/**`, `src/lib/**` (except `types.ts`), `src/components/**`,
  `src/styles/**`, `src/features/auth/**`, `src/features/landing/**`, `vite.config.ts`,
  `tsconfig*.json`, `index.html`, `src/test/**`.
- **W9:** `src/features/{dashboard,scan-intake,workspace,findings,functions}/**`.
- **W10:** `src/features/graph/**`.
- **W11:** `src/features/report/**`, `src/features/methodology/**`.

W8's router imports all pages from the final paths; W9 imports `GraphTab` and `ReportTab` from
`@/features/graph/GraphTab` and `@/features/report/ReportTab` inside workspace tabs. Named
exports only:

| File | Named export | Owner |
|---|---|---|
| `features/landing/LandingPage.tsx` | `LandingPage` | W8 |
| `features/auth/LoginPage.tsx` | `LoginPage` | W8 |
| `features/auth/RegisterPage.tsx` | `RegisterPage` | W8 |
| `features/dashboard/DashboardPage.tsx` | `DashboardPage` | W9 |
| `features/scan-intake/NewScanPage.tsx` | `NewScanPage` | W9 |
| `features/workspace/ScanWorkspacePage.tsx` | `ScanWorkspacePage` | W9 |
| `features/graph/GraphTab.tsx` | `GraphTab({ scanId, functionId? })` | W10 |
| `features/graph/GraphExplorerPage.tsx` | `GraphExplorerPage` | W10 |
| `features/report/ReportTab.tsx` | `ReportTab({ scanId })` | W11 |
| `features/methodology/MethodologyPage.tsx` | `MethodologyPage` | W11 |

## Routes (React Router, W8)

| Route | Component |
|---|---|
| `/` | `LandingPage` |
| `/login` | `LoginPage` |
| `/register` | `RegisterPage` |
| `/app` | `DashboardPage` (protected) |
| `/app/scan/new` | `NewScanPage` (protected) |
| `/app/scans/:id` | `ScanWorkspacePage` (protected) |
| `/app/scans/:id/graph` | `GraphExplorerPage` (protected) |
| `/methodology` | `MethodologyPage` (public) |

`/app/**` requires a logged-in user: calls `/auth/me`; on 401 redirects to `/login` preserving
the intended path.

## W8 library exports (W9–W11 must use these, not a second HTTP layer)

- `src/lib/api/client.ts`: `apiRequest`, `ApiError { status, code, message, details }`.
- `src/lib/api/index.ts`: the grouped client (`api.auth`, `api.scans`, `api.results`,
  `api.reports`, `api.analytics`, `api.meta`, `api.health`) and `queryKeys`.
- `src/lib/colors.ts`: `severityColor()`, `riskBandColor()`, `edgeTypeColor()`,
  `nodeKindColor()`.
- `src/components/ui/*`: `Button`, `Card`, `Badge`, `Alert`, `Tabs`, `Spinner`, `EmptyState`,
  `ErrorState`, `SeverityBadge`, `RiskBandBadge`, `ConfidenceBadge`, `PageHeader`.
- `src/styles/tokens.css`: colours, spacing, radii, typography, focus ring.

## Rules

- Semantic colours come from W8's helpers so HTML, CodeMirror markers, Cytoscape and reports
  use the same mapping. Light theme for app pages; dark code viewer; visible focus outlines;
  controls keyboard reachable; respect `prefers-reduced-motion`.
- All API calls go through W8's `apiRequest` (same-origin, `credentials: "include"`, parses the
  error envelope into `ApiError`; on `401` from `/auth/me` the protected-route wrapper redirects
  to `/login`). Features use TanStack Query with W8's query keys.
- User-controlled strings (filenames, code, rule messages, tool output) render as React text or
  CodeMirror documents — never `dangerouslySetInnerHTML`, `innerHTML` or raw HTML injection.
- Copy states the interpretation boundary: SAST findings are line-level rule evidence; CAG risk
  is a function-level "security-defect risk" signal, not a CWE or exploit proof; skipped
  functions are shown, never hidden.
- `src/lib/api/types.ts` is frozen: `snake_case` fields, string-literal unions for every enum,
  semantically identical to `backend/app/schemas/`.
