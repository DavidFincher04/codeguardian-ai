# Free deployment runbook — CodeGuardian AI

Owner: W1 (Infrastructure & Free Deployment). Audience: someone who has never used
Hugging Face Spaces or Neon before. Every command is copy-pasteable.

> **Facts checked 2026-12-28; persistent free deployment verified 2026-12-31.** Pricing
> and free-tier terms change often. Anything that could not be verified on that date is
> labelled **"verify before Day 19"**.

## 0. Read this first — the free-hosting situation on 2026-12-28

- **Neon Free Postgres** is free, permanent, no credit card: 100 projects, 1 GB storage
  per project, 100 CU-hours/project/month, 5 GB egress/project/month; idle compute
  scales to zero after 5 minutes and resumes automatically on the next query.
  (Source: `https://neon.com/pricing`, last updated 2026-12-23.)
- **Hugging Face Docker Spaces are NOT free on a personal free account as of
  2026-12-28.** The CPU Basic hardware is listed as FREE (2 vCPU, 16 GB RAM), but the
  HF pricing page lists "Host ZeroGPU, Gradio & Docker Spaces" under the paid **PRO**
  plan ($9/month) and "Create Gradio & Docker Spaces" under **Team** ($20/user/month).
  (Source: `https://huggingface.co/pricing`, checked 2026-12-28.)
- **Therefore this project never buys a paid plan.** Section (b) below gives the exact
  HF Docker Space steps *in case* a free route is available on the day (for example an
  education/community grant or a Team org already provided by the university — verify
  before Day 19). Section (e) gives the **free backup route that needs no paid plan
  and no card**: run the same container locally with Docker Compose and expose it with
  a Cloudflare Quick Tunnel, or use a free-tier container host if one is still free on
  the day.
- The container itself is free-route agnostic: any host that can run a Docker image
  with port 7860 and inject two environment secrets can run it.
- **Verified persistent free route (2026-12-31):** Neon Free Postgres + Render Free Web
  Service building `docker/Dockerfile` from `main`. The live public URL is
  `https://codeguardian-ai-5sfx.onrender.com/`; see section **e.3** for setup, caveats and
  the measured post-fix smoke evidence.

---

## (a) Neon — create a free project, database and connection string

1. Go to `https://neon.com/signup` (or `https://console.neon.tech`) and create a free
   account. No credit card is required for the Free plan. If asked to choose a plan,
   choose **Free**.
2. In the Neon Console click **New Project**.
   - Name: `codeguardian`
   - Postgres version: the default (16 or newer).
   - Region: the one closest to where the app will run (for example `AWS eu-central-1`
     or `AWS us-east-1`).
   - Click **Create project**.
3. Neon creates a default database named `neondb` and a role. You can keep `neondb`, or
   open **SQL Editor** and run `CREATE DATABASE codeguardian;` and use that database
   instead.
4. Open the project's **Connect** panel (or **Dashboard → Connection string**).
   - Choose the **direct** (non-pooled) connection string. The host must NOT end in
     `-pooler` — this avoids pooled-connection surprises with Alembic migrations.
   - Copy the string. It looks like:
     ```
     postgresql://neondb_owner:npg_XXXXXXXX@ep-xxxx-123456.eu-central-1.aws.neon.tech/neondb?sslmode=require
     ```
   - **Change the driver prefix** from `postgresql://` to `postgresql+psycopg://` so
     SQLAlchemy uses psycopg 3 (already installed in the image):
     ```
     postgresql+psycopg://neondb_owner:npg_XXXXXXXX@ep-xxxx-123456.eu-central-1.aws.neon.tech/neondb?sslmode=require
     ```
   - Keep `?sslmode=require`. Never commit this string; it contains the DB password.
5. Optional sanity check from your machine (needs `psql` or run inside the container):
   the app runs `alembic upgrade head` automatically on every container start, so you do
   not need to create tables by hand. The migrations are idempotent — a second start is
   a no-op.
6. **Free-plan behaviour to expect:** compute suspends after 5 minutes of inactivity
   and wakes on the next query in a few hundred milliseconds; if the project uses its
   100 CU-hours or 5 GB egress for the month, compute is suspended until the next
   billing period (data is not deleted). For a prototype this is plenty.

---

## (b) Hugging Face Docker Space (only if a free route exists — never pay)

> As of 2026-12-28 Docker Spaces require a paid PRO/Team plan on personal/org
> accounts. **Do not buy PRO.** First check `https://huggingface.co/pricing`; if Docker
> Spaces still require a paid plan, use the free backup route in section (e) instead.
> If your account can create a Docker Space without paying (for example a university
> Team org or a grant), the steps below are the exact procedure.

1. Create a Hugging Face account at `https://huggingface.co/join` (free).
2. Go to `https://huggingface.co/new-space`.
   - **Owner:** your account (or the org that has free Docker Space access).
   - **Space name:** `codeguardian`.
   - **License:** your choice (for example `mit`).
   - **Select the Space SDK:** **Docker** → **Blank**.
   - **Space hardware:** **CPU Basic** (2 vCPU, 16 GB RAM — listed FREE).
   - **Visibility:** Public.
   - Click **Create Space**.
3. Hugging Face creates a git repository
   `https://huggingface.co/spaces/<your-user>/codeguardian` containing a `README.md`
   with YAML front matter. Edit that `README.md` so the top of the file is exactly:
   ```yaml
   ---
   title: CodeGuardian AI
   emoji: 🛡️
   colorFrom: blue
   colorTo: indigo
   sdk: docker
   app_port: 7860
   ---
   ```
   Keep or replace the body below the front matter (a short project description is
   fine). `app_port: 7860` must match the container's `PORT` (7860) — this is also the
   Docker Space default.
4. Hugging Face Docker Spaces look for a **`Dockerfile` at the repository root** and
   build from the repository root. This repo keeps its Dockerfile at `docker/Dockerfile`
   (so it can be used by Docker Compose and CI), so copy it to the Space repo root
   when you assemble the Space repository (see section (c)).
5. In the Space page open **Settings → Variables and secrets** and add:
   - **Secrets** (encrypted, never shown in logs or the repo):
     - `DATABASE_URL` — the Neon string from (a), starting with
       `postgresql+psycopg://` and ending with `?sslmode=require`.
     - `JWT_SECRET` — a fresh random value of at least 32 characters. Generate one with
       `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
   - **Variables** (plain):
     - `ENV` = `production`
     - `COOKIE_SECURE` = `true`
   - Do **not** add `PORT`: the image defaults to 7860, which matches `app_port`.
   - Optional variables already defaulted inside the image (only set them if you change
     the layout): `FRONTEND_DIST_DIR=/app/frontend/dist`,
     `MODEL_ARTIFACT_DIR=/app/ml/artifacts/cag-gnn-v1`,
     `SEMGREP_RULES_DIR=/app/backend/rules/semgrep`,
     `EXPLANATIONS_DIR=/app/backend/rules/explanations`, `SEMGREP_BIN=semgrep`.
6. Save the secrets/variables. On the Space page, **Settings → Factory rebuild** (or a
   normal `git push`) triggers the build. The first build installs Node 20 (frontend
   build), CPU-only PyTorch, the backend and the SAST tools — expect roughly 5–15
   minutes (**verify before Day 19**; build minutes are not charged on CPU Basic, but
   confirm on the day). The runtime image contains no Node.js, no `node_modules`, no
   raw datasets and no secrets.

### What the container does on start

`docker/entrypoint.sh` (PID 1):

1. runs `docker/wait_for_db.py`, which retries `SELECT 1` with bounded retries
   (`DB_WAIT_MAX_ATTEMPTS`, default 30; `DB_WAIT_DELAY_SECONDS`, default 2.0 s);
   passwords are redacted from logs;
2. runs `alembic upgrade head`; if it fails the container exits non-zero with a clear
   error in the Space logs;
3. `exec`s **one** `uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-7860}"`
   process — no `--reload`, no `--workers`, no dev server.

---

## (c) Push / deploy the code and check `/api/v1/health`

### Option 1 — git push (works for HF Spaces and any git-based host)

From a checkout of this repository (after the W1 branch is merged to `main`):

```bash
# 1. Clone the empty Space repository (HF asks for a write token from
#    https://huggingface.co/settings/tokens — use a fine-grained token with
#    "Write access to contents/settings of your repos").
git clone https://huggingface.co/spaces/<your-user>/codeguardian /tmp/codeguardian-space
cd /tmp/codeguardian-space

# 2. Copy the application files into the Space repo. Never copy .git, .env,
#    backend/.venv, node_modules, ml/data/raw or local test data.
#    (On Windows PowerShell use Copy-Item with the same excludes, or use Git Bash/WSL.)
rsync -a --delete \
  --exclude '.git' --exclude '.env' --exclude '.env.*' \
  --exclude 'backend/.venv' --exclude '**/node_modules' \
  --exclude '**/__pycache__' --exclude '**/.pytest_cache' \
  --exclude 'ml/data/raw' --exclude 'ml/data/processed' \
  --exclude 'docs' --exclude 'PROGRESS.md' \
  /path/to/codeguardian/ /tmp/codeguardian-space/

# 3. Docker Spaces require the Dockerfile at the repo root.
cp docker/Dockerfile ./Dockerfile

# 4. Keep the Space YAML front matter in README.md (section (b) step 3) at the top.
#    Commit and push.
git add -A
git commit -m "Deploy CodeGuardian AI container"
git push
```

The Space page shows **Building → Running** and streams build logs. When it is
**Running**, the public URL is:

```
https://<your-user>-codeguardian.hf.space
```

### Option 2 — `hf` CLI upload

```bash
pip install -U "huggingface_hub[cli]"
hf auth login                 # paste a write token
# In a clean copy of the repo with docker/Dockerfile copied to ./Dockerfile and the
# Space README front matter in place:
hf upload <your-user>/codeguardian . --repo-type space
```

### Check health

```bash
curl -fsS https://<your-user>-codeguardian.hf.space/api/v1/health
```

Expected: **HTTP 200** even when degraded, with this shape:

```json
{
  "status": "degraded",
  "checks": {
    "database": {"ok": true, "detail": null},
    "worker": {"ok": true, "queue_depth": 0, "active_scan_id": null},
    "model": {"ok": true, "model_version": "cag-gnn-v1", "detail": null},
    "semgrep": {"ok": true, "version": "1.x.y", "detail": null},
    "bandit": {"ok": true, "version": "1.8.x", "detail": null}
  }
}
```

How to read it (truthful by contract, `docs/workstreams.md` §2.3):

- `status` is `"ok"` **only** when all five checks are ok; otherwise `"degraded"`.
- `database.ok` must be `true` in a correctly configured deployment. If it is `false`,
  re-check `DATABASE_URL` (driver prefix `postgresql+psycopg://`, `?sslmode=require`,
  correct password/host) and the Space logs.
- `worker.ok` is `true` only once the W3 worker thread is running; before W3 it reports
  `false` honestly and the app still starts.
- `model.ok` is `false` until the W6 artifact exists at `MODEL_ARTIFACT_DIR`
  (`ml/artifacts/cag-gnn-v1/`). A missing model never blocks startup; CAG scoring is
  simply reported unavailable.
- `semgrep` / `bandit` are installed from `backend/requirements-tools.txt`; they report
  `ok: true` with parsed versions. If one is missing, health reports `ok: false` with a
  detail such as `semgrep executable not found (semgrep)` — startup is unaffected.

Also open `https://<your-user>-codeguardian.hf.space/` in a browser to load the SPA,
and `https://<your-user>-codeguardian.hf.space/api/v1/health` directly in the browser.

Useful debugging commands:

```bash
# View Space logs (after `hf auth login`):
hf spaces logs <your-user>/codeguardian --tail 200

# Check the container process count inside the Space (should be one uvicorn process):
#   Space → Settings → Dev Mode / SSH, then: ps aux | grep uvicorn
```

---

## (d) Cold starts and warming the Space before a demo

- **Neon:** Free compute suspends after 5 minutes idle and resumes on the next query
  (usually a few hundred milliseconds, occasionally a few seconds). No manual wake-up
  is needed.
- **Hugging Face Spaces:** free Spaces sleep after a period of inactivity (**verify
  the current sleep timeout before Day 19** — historically 48 hours). When sleeping, the
  first request triggers a container start; expect **tens of seconds to a couple of
  minutes** before `/api/v1/health` answers, because the image must start, wait for
  Neon, run `alembic upgrade head` (a no-op after the first run) and import the app
  (PyTorch import alone can take several seconds on CPU Basic).
- **Warm it 5–10 minutes before a demo** (and again right before you present):

  ```bash
  for i in $(seq 1 30); do
    if curl -fsS --max-time 20 https://<your-user>-codeguardian.hf.space/api/v1/health; then
      echo; echo "warm after attempt $i"; break
    fi
    echo "attempt $i: not ready, retrying in 10s..."
    sleep 10
  done
  ```

  Then load `/` and sign in once so the frontend bundle and a database query are warm.
  If the Space uses the free backup route (section (e)), "warming" just means starting
  Docker Compose and opening the public tunnel URL before the demo.

---

## (e) Free backup route if HF free CPU is unavailable that day

**Use this whenever Docker Spaces are paid on the day (they are as of 2026-12-28) or
the Space is unavailable. It costs $0, needs no credit card, and runs the exact same
container image.**

### e.1 Primary backup: local Docker Compose + Cloudflare Quick Tunnel (recommended)

Any laptop with Docker Desktop can serve the full app publicly for the demo:

```bash
# Terminal 1 — start Postgres 16 + the app container (builds from docker/Dockerfile)
docker compose up --build

# Wait until the logs show "Application startup complete" and then:
curl -fsS http://localhost:7860/api/v1/health
```

```bash
# Terminal 2 — free temporary public HTTPS URL (no Cloudflare account needed;
# verify Quick Tunnels are still available on the day):
cloudflared tunnel --url http://localhost:7860
# cloudflared prints:  https://<random-words>.trycloudflare.com
curl -fsS https://<random-words>.trycloudflare.com/api/v1/health
```

- The Quick Tunnel URL is temporary (it changes each run) and stays up only while
  `cloudflared` and Docker Compose are running. Keep the laptop plugged in and disable
  sleep during the demo.
- **DNS provisioning delay (observed 2026-12-30):** `cloudflared` printed the hostname and
  registered its tunnel connection immediately, but the `trycloudflare.com` hostname returned
  authoritative DNS NXDOMAIN for several minutes (the successful run took ~15 minutes from
  creation to resolvable; earlier attempts showed the same delay). Do not kill the tunnel on
  the first NXDOMAIN — poll `https://cloudflare-dns.com/dns-query?name=<host>&type=A` until
  `Status` is `0` and then check `/api/v1/health`. Start the tunnel well before a demo.
- The local Compose stack uses `ENV=development`, `COOKIE_SECURE=false`, and a
  local-only database (`postgres:16` in the `db` service with the named volume
  `codeguardian_pgdata`, published only on `127.0.0.1:5433` so it does not collide
  with a local PostgreSQL on 5432). That is fine for a demo and for judging; cookies
  still work over the HTTPS tunnel.
- **Verified 2026-12-30** (Docker Engine 29.10.2, Compose v5.8.1, cloudflared 2026.12.2):
  the Compose stack plus Quick Tunnel `https://arguments-domains-passion-predictions.trycloudflare.com`
  (ephemeral) returned public health 200 (all checks ok), SPA `/` and `/login` 200 with CSP and
  security headers, JSON 404 for `/api/v1/nope`, and `scripts/smoke_public.py --fixture-dir
  fixtures/sample-project` exit 0 with all 11 checks ok. A temporary git-ignored override with
  `ENV: production` and `COOKIE_SECURE: "true"` also passed 11/11 over the HTTPS tunnel and
  returned a `Secure; HttpOnly` session cookie; the default development stack was restored
  afterwards. Full timings and evidence are in `docs/handoffs/W12.md`.
- If you want the demo to use the Neon database instead of the local one, create a local
  `docker-compose.override.yml` (git-ignored, not committed) so Compose merges the
  `DATABASE_URL` into the `app` service, then start with a strong `JWT_SECRET`:
  ```yaml
  services:
    app:
      environment:
        DATABASE_URL: postgresql+psycopg://...?sslmode=require
  ```
  ```bash
  JWT_SECRET='<32+ random chars>' docker compose up --build
  ```
  (Compose passes the shell's `JWT_SECRET` through; the `db` container still starts but
  the app connects to Neon.)
- If `cloudflared` is unavailable, `ngrok http 7860` (free account, random URL) or
  `ssh -R 80:localhost:7860 serveo.net` are alternatives — **verify before Day 19**.
  Never use a paid tunnel.

### e.2 Other free container hosts (only if verified free on the day)

These can run the same `docker/Dockerfile` from a GitHub repository. Free tiers change
frequently; **verify before Day 19** that the tier is still free, requires no card, and
allows a Dockerfile build. Do not enter payment details and do not upgrade.

- **Render — Free Web Service (Docker):** verified in use on 2026-12-31 — see **e.3**.
- **Koyeb — Free instance:** if still offered, deploy the GitHub repo with the
  `docker/Dockerfile`, expose port 7860, set the same four env vars.

If neither is free/available, use e.1 — it has no external dependency besides Docker
and `cloudflared`.

### e.3 Verified persistent free route (2026-12-31): Render Free + Neon Free

The project is deployed free of charge with no card on file: **Neon Free Postgres** (project
`morning-sun-59756077`, database `neondb`, direct non-pooler connection string using the
`postgresql+psycopg://` driver prefix and `?sslmode=require`) and **Render Free Web Service**
building `docker/Dockerfile` from `main` with `DATABASE_URL`, `JWT_SECRET`, `ENV=production`
and `COOKIE_SECURE=true` (secrets kept only in the host dashboards; never committed). The
container runs `alembic upgrade head` and then one Uvicorn process, as described above.

**Public URL:** `https://codeguardian-ai-5sfx.onrender.com/`

**Free-tier behaviour to expect**

- The free instance spins down when idle. The first request after idle or after a deploy can
  return HTTP 502 or time out for roughly 70–110 seconds while the container starts and
  migrations run; warm `/api/v1/health` responses then take about 0.4–0.8 s. Warm the URL
  before a demo (loop in section (d)).
- The free instance is small (reportedly 0.1 CPU / 512 MB RAM). C/C++ files-mode scans are
  much slower than locally (59 s for the 5-file sample project vs ~5 s on a laptop).
- Never enter card details or upgrade; if the free instance is unavailable or overloaded,
  use e.1 (local Compose + Cloudflare Quick Tunnel) as the fallback.

**Reliability incident and fix (`6a1a39d`)**

- Before this fix, the deployed app served the SPA, auth, paste scans, reports and analytics,
  but `/api/v1/health` returned `degraded` (Semgrep and Bandit `--version` probes timed out)
  and the 5-file files-mode scan was interrupted: polling received HTTP 502 about 46 s into
  the scan, and the scan finished `failed` with diagnostic `SERVER_RESTARTED` ("Server
  restarted before the scan finished - resubmit."). Render logs/metrics were not accessible,
  so the exact cause was **not confirmed**; the working hypotheses were memory pressure/OOM
  or CPU starvation on the free instance while the worker imported PyTorch and launched
  Semgrep.
- Commit `6a1a39d` on `main` (CI run `52994809723` passed all four jobs) reduces startup and
  scan resource use: ML artifact metadata checks no longer import PyTorch (torch/model load
  lazily only when scoring C/C++ functions); Torch uses single intra-op/inter-op threads and
  the entrypoint sets BLAS/OpenMP thread variables to 1; Semgrep runs with `--jobs=1
  --max-memory=256`; health tool probes accept installed package metadata plus a resolvable
  executable instead of spawning `--version` on every check (scans still report real tool
  failures).

**Post-fix live evidence (2026-12-31)**

- `GET /api/v1/health` → HTTP 200, `status: "ok"`; database, worker, model `cag-gnn-v1`,
  semgrep `1.190.0`, bandit `1.9.4` all `ok`.
- `backend\.venv\Scripts\python.exe scripts\smoke_public.py --base-url
  https://codeguardian-ai-5sfx.onrender.com --timeout 300 --poll-interval 3 --fixture-dir
  fixtures\sample-project` → **exit 0, all 11 checks ok** (`ok: true`):
  - `health_ms` 357.1;
  - paste scan `f5853a50-84a8-4e93-b5e9-aac6f5d7450c`: `completed` in 7.79 s, 4 Bandit
    findings (2 high, 2 low; CWE-78 ×2, CWE-259, CWE-327), JSON report version `1.0`, HTML
    report 25,531 bytes;
  - files scan `9faa1348-d1d4-4251-ac48-f6da298e4503`: `partial` in 59.27 s, 5 files, 16
    findings (7 Bandit, 9 Semgrep; high 7 / medium 6 / low 3), 9 C/C++ functions (8 scored:
    4 low / 4 high; 1 skipped `buffer.c::cleanup_example` with `UNSUPPORTED_CONSTRUCT`
    "Unsupported construct: goto"), `graph_mode: full`. No restart or `SERVER_RESTARTED`
    occurred during this run.
- Caveat: this is one post-fix run. The free instance is slow and could still fail under
  heavier load; treat the results above as measured evidence for this run, not a guarantee,
  and keep e.1 as the fallback.

---

## (f) Never add a paid plan

This is a zero-budget graduation prototype. Hard rules:

- Never upgrade Hugging Face to PRO/Team/Enterprise, never add a paid Space hardware
  (CPU Upgrade, GPU, Storage Bucket), never add a paid Render/Koyeb/Fly/Railway plan,
  never add a paid Neon Launch/Scale plan, never buy AI Gateway credits, never add a
  paid LLM/API/domain. If a page asks for a card, close it and use section (e.1).
- Neon: stay on **Free** (no card). Do not enable paid add-ons.
- HF: stay on **CPU Basic** if a free route exists. If Docker Spaces require payment,
  do not pay — switch to section (e.1).
- No paid services or dependencies are added to the repository by W1.

---

## Appendix — Local development with Docker Compose

```bash
# Build and start Postgres 16 + the app (migrations run automatically on start)
docker compose up --build

# Health (expect 200, database ok, worker/model may be honestly false)
curl -fsS http://localhost:7860/api/v1/health

# Second start is idempotent (alembic upgrade head is a no-op; data persists in the volume)
docker compose restart app

# Stop everything (keep the database volume)
docker compose down

# Stop and delete the database volume (fresh start)
docker compose down -v
```

What the stack does:

- `db`: `postgres:16`, user/password/database `codeguardian`, named volume
  `codeguardian_pgdata`, healthcheck `pg_isready -U codeguardian -d codeguardian`.
- `app`: built from `docker/Dockerfile` with build context `.`. It depends on `db`
  being healthy, maps `7860:7860`, and sets `ENV=development`,
  `DATABASE_URL=postgresql+psycopg://codeguardian:codeguardian@db:5432/codeguardian`,
  `JWT_SECRET` (override via the shell; default is the development placeholder
  `dev-change-me`), and `COOKIE_SECURE=false`.
- The entrypoint waits for the DB with bounded retries (`DB_WAIT_MAX_ATTEMPTS` default
  30, `DB_WAIT_DELAY_SECONDS` default 2.0 s), runs `alembic upgrade head`, then
  `exec`s one Uvicorn process on port 7860 (no reload, no multiple workers).

One-off shell in the app container (migrations are skipped if you pass a command after
the entrypoint's defaults are already run — the entrypoint still waits and migrates
first, then runs your command):

```bash
docker compose run --rm app sh
```

Run the infra tests locally (no Docker or database needed):

```bash
cd backend
python -m venv .venv && . .venv/Scripts/activate    # Windows Git Bash; or .venv\Scripts\Activate.ps1
pip install -e ".[dev]"
pytest tests/infra -q
```

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Container exits with `database not ready after 30 attempts` | `DATABASE_URL` wrong, Neon project paused/over quota, or DB host unreachable | Check the Space logs; confirm the Neon string uses `postgresql+psycopg://` and `?sslmode=require`; increase `DB_WAIT_MAX_ATTEMPTS`/`DB_WAIT_DELAY_SECONDS` for a slow network |
| Container exits with `alembic upgrade head failed` | Bad credentials, no permission, or DB unreachable mid-migration | Read the Alembic error above the message; test the same `DATABASE_URL` with `psql` |
| Space builds but page shows 502 / connection refused | App not listening on 7860 or still starting | Set `app_port: 7860`, check logs for `Uvicorn running on http://0.0.0.0:7860`, wait for cold start |
| `database.ok=false` but app is up | Neon scale-to-zero wake or wrong URL | Retry health once; if still false, recheck `DATABASE_URL` |
| `model.ok=false` | W6 artifact not present yet (expected before W6) | Include `ml/artifacts/cag-gnn-v1/` in the build when available; the app still runs |
| `semgrep.ok=false` / `bandit.ok=false` | Tool failed to install or is not on `PATH` | Check build logs for `requirements-tools.txt`; test `semgrep --version` in the container |
| `status="degraded"` with DB ok | Worker/model/Semgrep/Bandit not all ok | Expected until W3/W6 are integrated; check individual `checks` fields |
| HF page asks to upgrade to PRO to create a Docker Space | Docker Spaces are paid on personal free accounts (checked 2026-12-28) | Do not pay — use the free backup route in section (e.1) |
