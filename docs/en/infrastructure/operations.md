English | [Русский](../../ru/infrastructure/operations.md)

# Operations: running, checks, backup, troubleshooting

A practical guide to operating the stack: the first start, health checks,
stopping, backup, reset and typical problems. The theory — in
[compose.md](compose.md) and [services.md](services.md).

> Commands that delete data are irreversible. Before deleting, verify the path
> and make a backup.

---

## 1. Requirements

| Scenario | What is needed |
| --- | --- |
| The whole stack | Docker + Docker Compose with `include` support |
| MinerU | NVIDIA GPU + NVIDIA Container Toolkit; otherwise an external MinerU API |
| Backend locally | Python 3.12+, [uv](https://docs.astral.sh/uv/) |
| Frontend locally | Node.js 22 (CI/Docker) and npm |

---

## 2. First start

The shortest path — one command from the repo root: it creates the missing env
files from the templates (existing ones are not overwritten) and runs
`docker compose up -d --build`.

```sh
just up
```

With MinerU (GPU):

```sh
just up-mineru
```

Manually:

```powershell
# from the repo root
Copy-Item infra/.env.example infra/.env
Copy-Item backend/.env.example backend/.env
Copy-Item frontend/.env.example frontend/.env

# open backend/.env and fill in LLM_API_KEY (and MINERU_* if needed)
docker compose up --build
```

The compose configuration can be validated without starting:

```powershell
docker compose config > $null
docker compose --profile mineru config > $null
```

Expected addresses:

| What | URL |
| --- | --- |
| API | <http://localhost:8000> |
| Swagger | <http://localhost:8000/docs> |
| Health | <http://localhost:8000/health> |
| Frontend | <http://localhost:3000> |
| SeaweedFS S3 | <http://localhost:8333> |
| Qdrant HTTP | <http://localhost:6333> |
| MinerU (external) | <http://localhost:8001> |

The first MinerU start is a long image build with models; the healthcheck has
`start_period: 120 s`, so do not consider the container failed immediately.

---

## 3. Health checks

```powershell
# API: liveness (does NOT check the DB/S3/MinerU/LLM!)
curl.exe http://localhost:8000/health
curl.exe http://localhost:8000/

# documents of an enterprise
curl.exe "http://localhost:8000/api/v1/enterprises/acme/knowledge/documents?limit=5"

# frontend
curl.exe -I http://localhost:3000/

# PostgreSQL (psql, not pg_isready: it does not check the DB exists)
docker compose exec db psql -U postgres -d hackathon -tAc "select 1"

# MinerU (if the profile is enabled)
curl.exe http://localhost:8001/v1/health

# S3: TCP check of the port
Test-NetConnection 127.0.0.1 -Port 8333
```

Important: `/health` is **liveness** — it returns `ok` even if S3, MinerU or
the LLM are unavailable. For diagnostics use the logs and real operations
(upload/processing/`ask`).

Logs:

```powershell
docker compose logs -f api
docker compose logs -f db
docker compose logs -f mineru
docker compose ps
```

---

## 4. Stopping and reset

```powershell
# stop the containers
docker compose down

# stop and remove the containers (bind data stays)
docker compose down -v
```

`down -v` does not delete bind data. Removal — manually and deliberately:

```powershell
# PostgreSQL (irreversible)
Remove-Item -Recurse -Force .\infra\db\data\pgdata

# S3 objects (irreversible)
Remove-Item -Recurse -Force .\infra\seaweedfs\data\*

# Qdrant (currently unused)
Remove-Item -Recurse -Force .\infra\qdrant\data\*

# local knowledge cache (irreversible; S3 copies stay when S3_ENABLED=true)
Remove-Item -Recurse -Force .\backend\knowledge\processed\*
Remove-Item -Recurse -Force .\backend\knowledge\external\*
```

After a PostgreSQL reset, the tables are recreated at API startup
(`AUTO_CREATE_TABLES=true`).

---

## 5. Backup and restore

### 5.1 PostgreSQL

```powershell
# from the repo root
docker compose exec -T db pg_dump -U postgres -d hackathon > infra\db\backup.sql
```

Restore into an empty DB:

```powershell
Get-Content infra\db\backup.sql | docker compose exec -T db psql -U postgres -d hackathon
```

- `infra/db/backup.sql` and `*.dump` are excluded from git.
- If you changed `POSTGRES_USER`/`POSTGRES_DB`, substitute them.
- For large DBs use `pg_dump -Fc` and `pg_restore`.

### 5.2 S3 (SeaweedFS)

The simplest consistent backup — with the services stopped:

```powershell
docker compose stop seaweedfs
Compress-Archive -Path infra\seaweedfs\data\* -DestinationPath infra\seaweedfs-backup.zip
docker compose start seaweedfs
```

Or use an S3 client (`mc`, `aws s3 sync`) with the keys from `infra/.env`.
Remember: the bucket contains originals and MinerU archives, which may be
confidential.

### 5.3 Local `knowledge/`

`backend/knowledge/external` and `processed` are a working cache. When
`S3_ENABLED=true` originals and archives are restored from S3, so the cache can
be lost without data loss; when `S3_ENABLED=false` it is the only copy.

---

## 6. Local run without Docker

### Backend

```powershell
cd backend
Copy-Item .env.local.example .env
uv sync
uv run uvicorn app.main:app --reload
```

By default SQLite `./app.db` and `S3_ENABLED=false`. Processing needs a
reachable MinerU (`MINERU_API_URL`); an external API can be specified.

### Frontend

```powershell
cd frontend
Copy-Item .env.example .env
npm ci
npm run dev     # http://localhost:3000
```

The frontend still runs on the mock engine and does not call the API — the
backend is not required for it.

---

## 7. Troubleshooting

| Symptom | Likely cause | Action |
| --- | --- | --- |
| `api` does not start, logs show `Missing S3 settings` | `S3_ENABLED=true` but endpoint/access/secret/bucket are not set | set `S3_*` in env (in Docker the keys come from `infra/.env`) |
| `api` does not start, `KNOWLEDGE_CHUNK_OVERLAP must be smaller...` | overlap ≥ chunk size | reduce `KNOWLEDGE_CHUNK_OVERLAP` |
| `api` does not start with a `ValueError`, `APP_ENV` | invalid value | `local|test|docker|production` |
| `docker compose` does not see variables | one of the `.env` files is missing | create `infra/.env`, `backend/.env`, `frontend/.env` (or run `just bootstrap`) |
| Document processing `failed` | MinerU not running/unreachable, wrong `MINERU_API_URL`, GPU OOM | `docker compose --profile mineru up`, check `MINERU_API_URL`, `mineru` logs |
| `POST .../process` → `503 MinerU is not configured` | empty `MINERU_API_URL` | set the MinerU URL |
| A document is stuck in `processing` | API restart during processing | no auto-recovery; repeat `POST .../process` (the `processing` status yields `409`) — update the status manually/via the DB if needed |
| `/ask` → `503 LLM is not configured` | `LLM_BASE_URL` and/or `LLM_MODEL` not set | fill in `.env`, restart the API |
| `/ask` → `502` | the LLM returned an error/invalid response | check the key, quotas, provider availability, logs |
| `/ask` → `504` | LLM timeout | increase `LLM_TIMEOUT_SECONDS` or check the network |
| `/ask` always `insufficient` | empty DB, documents not `processed`, too strict settings | check `GET /documents`, process documents, lower `RAG_MIN_SCORE`/`top_k` |
| Upload → `413` | the file exceeds `KNOWLEDGE_MAX_UPLOAD_BYTES` | raise the limit or shrink the file |
| Upload → `409` | the same SHA-256 already exists for the enterprise | delete the old document or upload a different file |
| Upload → `400` | empty file, unsupported extension/name | allowed extensions: pdf, docx, xlsx, pptx, html, htm, md, txt |
| `422` on `enterprise_id` | fails the regex | Latin letters/digits, `_`, `-`; start with a letter/digit; ≤ 64 chars |
| CORS error from the browser | `CORS_ORIGINS` lacks `http://localhost:3000` | add the origin to `backend/.env`, restart the API |
| Frontend does not see the API | integration not yet made | the frontend runs on the mock; see [../frontend/integration.md](../frontend/integration.md) |
| Port 3000 conflict | `web` and the `dev`/`prod` profile running together | stop the extra service or use `npm run dev` |
| MinerU does not start | no GPU/NVIDIA toolkit, not enough memory, long build | check `docker compose --profile mineru logs mineru`, drivers, `shm_size` |
| Qdrant "is not used" | this is expected | the backend does not connect Qdrant; see [services.md](services.md) |
| `curl` in PowerShell behaves oddly | the `Invoke-WebRequest` alias | use `curl.exe` |
| Windows + Docker dev hot reload does not work | no polling | `WATCHPACK_POLLING=true` is set in compose |

---

## 8. "The stack works" checklist

1. `docker compose ps` — `db`, `seaweedfs` healthy; `api` healthy.
2. `curl.exe http://localhost:8000/health` → `{"status":"ok",...}`.
3. `curl.exe "http://localhost:8000/api/v1/enterprises/acme/knowledge/documents"` →
   `200`, a list (possibly empty).
4. Upload `.md`/`.txt`/PDF → `201`.
5. `POST /documents/{id}/process` → `202`; wait for `processed`.
6. `POST /search` → non-empty `results`.
7. `POST /ask` with a configured LLM → `200`; or `insufficient: true` when
   there is no context.
8. The frontend on `:3000` opens (in mock mode).

---

## Related documents

- [compose.md](compose.md)
- [services.md](services.md)
- [../backend/api-contract.md](../backend/api-contract.md)
- [../backend/configuration.md](../backend/configuration.md)
