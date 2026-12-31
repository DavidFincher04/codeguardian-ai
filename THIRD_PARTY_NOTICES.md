# Third-Party Notices

CodeGuardian AI is licensed under the MIT License (see [`LICENSE`](LICENSE)).
This file summarizes the third-party components actually used by the project
and their licenses, verified against `backend/pyproject.toml`,
`backend/requirements-tools.txt`, `frontend/package.json`,
`frontend/package-lock.json`, `e2e/package.json`, `e2e/package-lock.json` and
installed package metadata on 2026-12-31. Backend manifests declare version
ranges; the versions listed below are those resolved in the verification
environment, while frontend/E2E versions are pinned by their lockfiles.

**This file is a summary, not legal advice.** The license texts shipped with
each component govern that component; see the package metadata and license
files in the corresponding distribution, wheel, or npm package for the full
text. Transitive dependencies are not enumerated here.

## Python backend runtime

| Component | Version | License |
|---|---|---|
| FastAPI | 0.169.1 | MIT |
| Starlette | 1.11.2 | BSD-3-Clause |
| Uvicorn (`uvicorn[standard]`) | 0.58.0 | BSD-3-Clause |
| SQLAlchemy | 2.1.10 | MIT |
| Alembic | 1.20.1 | MIT |
| psycopg (`psycopg[binary]`) | 3.3.11 | LGPL-3.0-only |
| Pydantic | 2.14.4 | MIT |
| pydantic-settings | 2.16.4 | MIT |
| PyJWT | 2.15.1 | MIT |
| argon2-cffi (Argon2id password hashing) | 25.1.0 | MIT |
| python-multipart | 0.0.37 | Apache-2.0 |
| Jinja2 | 3.1.6 | BSD-3-Clause |
| PyYAML | 6.0.5 | MIT |
| tree-sitter | 0.25.2 | MIT |
| tree-sitter-cpp | 0.23.4 | MIT |
| NetworkX | 3.7 | BSD-3-Clause |
| NumPy | 2.5.5 | BSD-3-Clause |
| PyTorch | 2.16.0 | BSD-3-Clause |

Notes:

- Passwords are hashed with Argon2id via `argon2-cffi`; passlib/bcrypt are not
  used.
- C/C++ parsing uses `tree-sitter` with the `tree-sitter-cpp` grammar.
- NumPy and PyTorch distributions bundle some components under additional
  permissive licenses (as reflected in their package metadata); the project
  uses them under their BSD-3-Clause license.

## Python development and test dependencies

| Component | Version | License |
|---|---|---|
| pytest | 9.2.0 | MIT |
| pytest-cov | 7.1.0 | MIT |
| httpx | 0.29.0 | BSD-3-Clause |

## External analysis tools (invoked as separate binaries)

| Component | Version | License |
|---|---|---|
| Bandit | 1.9.4 | Apache-2.0 |
| Semgrep OSS | 1.190.0 | LGPL-2.1-or-later |

Bandit and Semgrep are installed from `backend/requirements-tools.txt` and
invoked as fixed-argument subprocesses. They are not linked into, imported by,
or modified by CodeGuardian AI. Semgrep is distributed under
LGPL-2.1-or-later; its source and license text are available from its
distribution.

## Frontend runtime

| Component | Version | License |
|---|---|---|
| React | 18.3.1 | MIT |
| React DOM | 18.3.1 | MIT |
| React Router DOM | 6.30.6 | MIT |
| TanStack React Query | 5.109.0 | MIT |
| Cytoscape | 3.35.1 | MIT |
| CodeMirror (`codemirror`) | 6.0.2 | MIT |
| `@codemirror/state` | 6.7.6 | MIT |
| `@codemirror/view` | 6.44.5 | MIT |
| `@uiw/react-codemirror` | 4.25.16 | MIT |
| `@codemirror/lang-cpp` | 6.0.3 | MIT |
| `@codemirror/lang-css` | 6.3.1 | MIT |
| `@codemirror/lang-html` | 6.4.12 | MIT |
| `@codemirror/lang-javascript` | 6.2.5 | MIT |
| `@codemirror/lang-json` | 6.0.2 | MIT |
| `@codemirror/lang-python` | 6.2.1 | MIT |

## Frontend build, test and E2E dependencies

| Component | Version | License |
|---|---|---|
| Vite | 5.4.21 | MIT |
| `@vitejs/plugin-react` | 4.7.0 | MIT |
| Vitest | 2.1.9 | MIT |
| jsdom | 25.0.1 | MIT |
| Playwright (`@playwright/test`, frontend and `e2e/`) | 1.66.1 | Apache-2.0 |
| `@axe-core/playwright` (E2E devDependency) | 4.14.1 | MPL-2.0 |
| axe-core (transitive via `@axe-core/playwright`) | 4.14.1 | MPL-2.0 |
| TypeScript | 5.6.3 | Apache-2.0 |
| `@testing-library/react` | 16.3.3 | MIT |
| `@testing-library/jest-dom` | 6.9.1 | MIT |
| `@testing-library/user-event` | 14.6.15 | MIT |
| `@types/node`, `@types/react`, `@types/react-dom`, `@types/cytoscape` | 20.19.43 / 18.3.33 / 18.3.7 / 3.21.9 | MIT |

## Dataset

The `cag-gnn-v1` model was trained on the **Devign / CodeXGLUE
defect-detection** dataset. The Microsoft CodeXGLUE repository is distributed
under the MIT License; the Hugging Face mirror metadata tags the dataset as
`c-uda` (custom, not further specified). Raw and processed dataset files are
**not redistributed** in this repository and are git-ignored
(`ml/data/raw`, `ml/data/processed`). Only download/preprocessing scripts,
split manifests (IDs/hashes), derived metrics and the trained model artifact
are committed. See `ml/data/README.md` and `docs/evaluation-report.md`.

## Disclaimer

This notice is provided for informational convenience only and is not legal
advice. Each third-party component remains governed by its own license terms;
consult the component's package metadata or distribution for the complete
license text and copyright notices.
