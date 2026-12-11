# Runbook: Incident Response

Triage procedure when the corporate RAG stack is degraded or down. Work top to
bottom: assess, identify, contain, escalate, then write it up.

## Trigger

- `just health` fails or returns non-200.
- Users report errors: uploads failing, empty/failed answers (`/ask` 502),
  web app cannot reach the API.
- `just ps` shows a container restarting, unhealthy, or exited.
- Suspected security event: leaked key, unexpected traffic, data exposure.

## Prerequisites

- Access to the host running the stack, with Docker privileges.
- Repository checked out at the currently deployed revision (`git log -1`).
- `infra/.env` and `backend/.env` values available (service names, ports,
  which secrets are configured).

## Steps

### 1. Assess (2 minutes)

Run from the repository root:

```sh
just health              # API liveness: HTTP 200 + JSON, or connection error
just ps                  # which container is unhealthy / restarting / exited
just logs                # last 150 lines of every service, live
just logs api            # or focus on one service: api, web, db, seaweedfs, qdrant, mineru
```

Quick interpretation:

| Symptom | First suspect |
| --- | --- |
| `api` restarting, db errors in logs | `db` unhealthy (below) |
| `api` up, `/ask` returns 502 | LLM key/billing/outage (below) |
| upload fails with S3/NoSuchBucket errors | `seaweedfs` (below) |
| PDF upload hangs/fails, DOCX/TXT fine | `mineru` not running (below) |
| `web` fine but API calls fail | `api` down or CORS (check `CORS_ORIGINS`) |

### 2. Common failures and fixes

#### 2.1 `db` unhealthy / api cannot reach PostgreSQL

```sh
just logs db
docker compose ps db
```

- **Disk full** (host volume `infra/db/data/pgdata`): free space on the host,
  then `docker compose restart db`.
- **Crash loop after interrupted first init**: the healthcheck probes the real
  database (`psql ... -d hackathon`), so an unusable cluster shows as
  `unhealthy`. If the data directory is fresh/broken and holds nothing of
  value, wipe and re-init: `docker compose down` , delete `infra/db/data`,
  `docker compose up -d` (loses all relational data — only for disposable envs).
- **Verified data damage**: restore from backup —
  [backup-restore.md](backup-restore.md).

#### 2.2 S3 bucket missing / upload errors mentioning SeaweedFS

```sh
just logs seaweedfs
just logs api
```

- The API creates the bucket on startup (`ensure_bucket`) when
  `S3_ENABLED=true`. If `seaweedfs` restarted with an empty data dir or a
  changed `S3_BUCKET`, restart the API after the storage is healthy:

  ```sh
  docker compose up -d --force-recreate api
  ```

- `S3_BUCKET` mismatch between consumers: `infra/.env` feeds both `seaweedfs`
  and `api` — verify the value, then recreate both:

  ```sh
  docker compose up -d --force-recreate seaweedfs api
  ```

#### 2.3 LLM 502 on `POST /ask`

- The API returns 502 when there is retrieved context but the DeepSeek call
  fails. Upload and search keep working.
- Check `LLM_API_KEY` in `backend/.env` is non-empty and valid; check the
  DeepSeek status page / billing. Fix the key, then apply without a full
  rebuild:

  ```sh
  docker compose up -d --force-recreate api
  ```

- Rotation procedure: [secrets-rotation.md](secrets-rotation.md).

#### 2.4 MinerU down (PDF parsing)

- MinerU only runs with `docker compose --profile mineru` (`just up-mineru`).
  If it is not started, PDF uploads fail while other formats still work.
  Either start it (`just up-mineru`, needs GPU) or point `MINERU_API_URL` in
  `backend/.env` to an external MinerU API and recreate `api`.
- If it runs but is unhealthy (120s model warm-up is normal):

  ```sh
  just logs mineru
  nvidia-smi                  # GPU visible on the host
  docker compose restart mineru
  ```

### 3. Contain

- Stop the affected service to stop user-visible errors or data writes:

  ```sh
  docker compose stop api          # API is the only service that writes
  docker compose stop mineru       # if the GPU box is the problem
  ```

- Suspected credential leak: rotate immediately —
  [secrets-rotation.md](secrets-rotation.md) (POSTGRES_PASSWORD,
  S3_ACCESS_KEY/S3_SECRET_KEY, LLM_API_KEY, MINERU_API_KEY).
- Suspected hostile traffic: take `api`/`web` behind the firewall (or enable
  Cloudflare under-attack mode / WAF rules) before bringing services back.
- Preserve evidence before wiping anything: copy `just logs` output and,
  if needed, snapshot volumes (see [backup-restore.md](backup-restore.md)).

### 4. Escalate

Send this template to the responsible owner / team channel:

```text
INCIDENT: <short title>
Severity: S1 (all users down) | S2 (major feature broken) | S3 (minor/degraded)
Detected: <UTC time> via <monitor/user report>
Affected: <services, e.g. api + db; user impact in one line>
Current state: <what just ps / just health show>
Actions taken: <restarts, rotations, rollbacks — with times>
Owner: <name>  Comms: <channel>  Next update: <time>
```

Escalate to the platform/host owner if: disk is full on the host, the GPU
driver is misbehaving, or credentials may have been exfiltrated.

### 5. Postmortem notes

Within a few days, record (one page is enough):

- Timeline: detection → diagnosis → mitigation → resolution (UTC).
- Root cause and contributing factors (what made it possible).
- What restored service, and what would have prevented it.
- Action items with owners: monitoring/alert that would have caught it,
  runbook updates, config or code fixes.
- For S1/S2: also note the data-loss window and whether backups were used.

## Verification

- `just health` returns HTTP 200 with a JSON body.
- `just ps` shows every service `running (healthy)`.
- One real user flow passes: upload a document, run a search, get an answer
  from `POST /api/v1/ask`.

## Rollback

If the incident started with a deploy, roll the code back —
[deploy.md](deploy.md) § "Rollback a bad deploy". If data was damaged, restore
from backup — [backup-restore.md](backup-restore.md).
