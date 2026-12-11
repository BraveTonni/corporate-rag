# Runbook: Deploy / Update the Stack

How to bring the corporate RAG platform up for the first time, ship a new
version, and verify or roll back the result.

## Trigger

- Fresh installation on a development machine or a server.
- A new commit/tag needs to go live (rebuild `api`, `web`, optionally `mineru`).
- Infrastructure images (Postgres, SeaweedFS, Qdrant) need a version bump.
- A deploy went wrong and the previous version must be restored.

## Prerequisites

- `just` installed (<https://github.com/casey/just>) and Docker with Compose
  v2.20+ (`docker compose version` — the root `compose.yaml` uses `include:`).
- Free host ports (defaults, all bound to `127.0.0.1` via `*_BIND`): 8000 (`api`),
  3000 (`web`), 6333/6334 (`qdrant`), 8333 (`seaweedfs`), 8001 (`mineru`, only
  with the `mineru` profile).
- For `just up-mineru`: NVIDIA GPU + NVIDIA Container Toolkit; the MinerU image
  is built locally and is large.
- Git working tree clean enough to `git checkout` tags for rollback.

## Steps

### 1. First-time deploy

1. Get the code and prepare configuration (creates `infra/.env`,
   `backend/.env`, `frontend/.env` from the committed `*.env.example`
   templates; existing files are never overwritten):

   ```sh
   git clone https://github.com/BraveTonni/corporate-rag.git
   cd corporate-rag
   just bootstrap
   ```

2. Set secrets in the freshly created env files:

   - `backend/.env`: set `LLM_API_KEY` (DeepSeek, `LLM_BASE_URL` defaults to
     `https://api.deepseek.com/v1`). Upload and search work without it, but
     `POST /ask` returns 502 until the key is set. Set `MINERU_API_KEY` if your
     MinerU endpoint requires one.
   - `infra/.env`: defaults are fine for local development. Change
     `POSTGRES_PASSWORD`, `S3_ACCESS_KEY`/`S3_SECRET_KEY`, and `QDRANT_API_KEY`
     before any shared deployment (see the hardening checklist below).

3. Start the stack:

   ```sh
   just up          # db, seaweedfs, qdrant, api, web
   just up-mineru   # additionally build+start the GPU MinerU service
   ```

4. Optionally load the demo corpus (requires a running API; uses the
   `documents/import-processed` endpoint, so no MinerU/GPU run is needed):

   ```sh
   just seed        # backend/scripts/seed_corpus.py, API defaults to http://localhost:8000
   ```

### 2. Shipping a new version (application code)

The `api`, `web`, and `mineru` images are built locally
(`pull_policy: build`), so a rebuild is part of the deploy:

```sh
git pull --ff-only
just up                 # rebuilds api and web images, recreates changed containers
just up-mineru          # only if the MinerU image/code changed too
```

Data survives updates: PostgreSQL, SeaweedFS, and Qdrant store everything in
bind mounts under `infra/` (`infra/db/data/pgdata`, `infra/seaweedfs/data`,
`infra/qdrant/data`), and `docker compose up -d` only recreates containers
whose configuration changed.

### 3. Updating infrastructure images

Image tags live in `infra/.env` (`POSTGRES_IMAGE`, `SEAWEEDFS_IMAGE`,
`QDRANT_IMAGE`, `MINERU_*`). To upgrade:

1. Snapshot data first — see [backup-restore.md](backup-restore.md).
2. Edit the tag(s) in `infra/.env` (e.g. `QDRANT_IMAGE=qdrant/qdrant:v1.21.0`).
3. Apply:

   ```sh
   docker compose pull
   docker compose up -d
   ```

Postgres major upgrades need a dump/restore cycle (data directory format
changes); do not just bump the major version.

### 4. Migrations / schema

- The backend creates its tables from SQLAlchemy metadata at startup when
  `AUTO_CREATE_TABLES=true` in `backend/.env` (`backend/app/main.py` calls
  `init_db()` during lifespan). There is no separate migration step.
- `infra/db/init/*.sql` runs only when PostgreSQL initializes an **empty** data
  directory (first start of a fresh volume) — it is database bootstrap, not a
  migration mechanism.
- For production: after the first successful run, set `AUTO_CREATE_TABLES=false`
  so schema changes require a deliberate action instead of silently applying.

### 5. Verify the deploy

```sh
just health             # expect HTTP 200 and a JSON body (app name, version, llm_configured, ...)
just ps                 # every service should be "running (healthy)"
just logs api           # scan startup logs for errors
```

- API docs: `http://localhost:8000/docs`
- Web app: `http://localhost:3000`
- Smoke test a real answer: upload a document via the web UI or API, then call
  `POST /api/v1/ask` (needs `LLM_API_KEY`).

### 6. Rollback a bad deploy

1. Find the previous release and check it out:

   ```sh
   git fetch --tags
   git checkout <previous-release-tag>   # e.g. git checkout v1.2.0
   ```

2. Redeploy (rebuilds the images at the old code revision):

   ```sh
   just up
   ```

3. If an infrastructure image upgrade broke something, revert the tag in
   `infra/.env` to the previous value and run `docker compose up -d`.
4. If data was damaged (bad migration, corrupted volume), restore from backup —
   see [backup-restore.md](backup-restore.md). As a last resort
   `just destroy` resets everything (deletes all data), followed by
   `just up` and a restore.

## First production hardening checklist

Before exposing the stack beyond `localhost`:

- [ ] Change defaults in `infra/.env`: `POSTGRES_PASSWORD` (default `postgres`),
      `S3_SECRET_KEY`/`S3_ACCESS_KEY` (default `ragsecret`/`ragadmin`),
      `QDRANT_API_KEY` (default `qdrant-dev-secret`).
- [ ] Set real secrets in `backend/.env`: `LLM_API_KEY`, `MINERU_API_KEY` (if used).
- [ ] Keep every `*_BIND` at `127.0.0.1` (`API_BIND`, `FRONTEND_BIND`,
      `QDRANT_BIND`, `S3_BIND`, `MINERU_BIND`) and publish only `web`/`api`
      through a reverse proxy; or firewall the ports to a trusted network.
- [ ] Set `CORS_ORIGINS` in `backend/.env` to the exact production origins
      (JSON array, e.g. `["https://rag.example.com"]`) — no wildcard with
      `allow_credentials=true`.
- [ ] `DEBUG=false` and `APP_ENV=production` in `backend/.env`.
- [ ] After the first successful startup: `AUTO_CREATE_TABLES=false` in
      `backend/.env`.
- [ ] Put the stack behind Cloudflare (or an equivalent) with the WAF enabled
      and TLS terminated there; restrict the origin so it only accepts
      Cloudflare/proxy traffic.
- [ ] Schedule backups and test a restore (see
      [backup-restore.md](backup-restore.md)).

## Verification

- `just health` returns 200 and `just ps` shows all services healthy.
- One document uploaded, indexed, and answered end-to-end after the deploy.

## Rollback

See step 6 above: previous git tag + `just up` for application code, previous
image tag in `infra/.env` for infrastructure, backup restore for data.
