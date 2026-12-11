English | [Русский](../../ru/infrastructure/services.md)

# Infrastructure services

The infrastructure module [`infra/compose.yaml`](../../../infra/compose.yaml)
starts PostgreSQL, SeaweedFS (S3), Qdrant and MinerU. The API and the frontend
are application services (`backend/`, `frontend/`); they are described in
[compose.md](compose.md).

| Service | Role | Used by the backend |
| --- | --- | --- |
| `db` (PostgreSQL) | documents and chunks | ✅ required |
| `seaweedfs` | S3-compatible durable storage | ✅ when `S3_ENABLED=true` |
| `qdrant` | vector DB (groundwork) | ⛔ no |
| `mineru` | document parsing | ✅ for processing |

---

## 1. PostgreSQL (`db`)

| Parameter | Value |
| --- | --- |
| Image | `${POSTGRES_IMAGE}`, in the example `postgres:17-alpine` |
| Port | not published to the host; reachable inside the network as `db:5432` |
| Data | `infra/db/data/pgdata:/var/lib/postgresql/data` |
| Init | `infra/db/init:/docker-entrypoint-initdb.d:ro` |
| Healthcheck | `psql -U $POSTGRES_USER -d $POSTGRES_DB -tAc 'select 1'`, interval 5 s, timeout 5 s, retries 10 |
| Restart | `unless-stopped` |

Variables: `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` (from
`infra/.env`). The API receives the DSN:

```text
postgresql+asyncpg://${POSTGRES_USER}:${POSTGRES_PASSWORD}@db:5432/${POSTGRES_DB}
```

### 1.1 Schema

- The tables `knowledge_documents` and `knowledge_chunks` are created by the
  backend itself at startup (`AUTO_CREATE_TABLES=true`,
  `Base.metadata.create_all`).
- `infra/db/init/001_bootstrap.sql` is executed by the official entrypoint only
  during the **first** initialization of an empty cluster; currently the file
  contains only placeholder comments.
- There is no Alembic/migrations. Production needs a move to migrations.

More on the tables: [../backend/data-model.md](../backend/data-model.md).

### 1.2 Backup and reset

From the `infra/` directory:

```powershell
# dump
docker compose exec -T db pg_dump -U postgres -d hackathon > db\backup.sql

# stop and delete data (irreversible!)
docker compose down
Remove-Item -Recurse -Force .\db\data\pgdata
docker compose up --build
```

If `POSTGRES_USER`/`POSTGRES_DB` were changed in `.env`, substitute them in the
command. More: [operations.md](operations.md).

---

## 2. SeaweedFS (`seaweedfs`)

| Parameter | Value |
| --- | --- |
| Image | `${SEAWEEDFS_IMAGE}`, in the example `chrislusf/seaweedfs:4.57` |
| Command | `weed mini -dir=/data` |
| S3 API | `${S3_BIND}:${S3_PORT}:8333` (default `127.0.0.1:8333`) |
| Inside the network | `http://seaweedfs:8333` |
| Data | `infra/seaweedfs/data:/data` |
| Healthcheck | TCP `nc -z 127.0.0.1 8333`, interval 5 s, retries 20 |
| Restart | `unless-stopped` |

Variables: `S3_ACCESS_KEY`, `S3_SECRET_KEY`, `S3_BUCKET`, `S3_REGION`
(`infra/.env`); they are passed into the container as `AWS_ACCESS_KEY_ID`,
`AWS_SECRET_ACCESS_KEY`, `S3_BUCKET`.

### 2.1 What is stored

```text
bucket: corporate-rag (S3_BUCKET)
├── external/<enterprise>/<sha256>_<file>     # original documents
└── processed/<document_id>/mineru.zip        # MinerU result archive
```

- The S3 key of an original equals the document's `source_path`.
- Bucket: the backend calls `ensure_bucket` at startup (head → create if
  missing). `infra/README.md` also claims that `weed mini` creates the bucket
  from `S3_BUCKET`; this was not verified within the documentation, but
  `ensure_bucket` covers the scenario.
- Client: boto3, path-style addressing, `s3v4` signature, 3 retries.

### 2.2 Error behavior

| Operation | On an S3 error |
| --- | --- |
| upload (`POST /documents`) | `502 upstream_error` — the document is not created |
| processing (MinerU archive) | a warning in the log, the document is still `processed` |
| sync (mirroring) | a warning, the file is registered |
| delete (`delete_prefix`) | a warning, HTTP `204` anyway |
| application start | `ensure_bucket` may fail — the application does not start |

`S3_ENABLED=false` (the local scenario) disables all S3 operations; the local
`knowledge/` remains the only storage.

---

## 3. Qdrant (`qdrant`)

| Parameter | Value |
| --- | --- |
| Image | `${QDRANT_IMAGE}`, in the example `qdrant/qdrant:v1.20.3` |
| HTTP API | `${QDRANT_BIND}:${QDRANT_HTTP_PORT}:6333` (default `127.0.0.1:6333`) |
| gRPC | `${QDRANT_BIND}:${QDRANT_GRPC_PORT}:6334` |
| API key | `QDRANT__SERVICE__API_KEY=${QDRANT_API_KEY}` |
| Data | `infra/qdrant/data:/qdrant/storage` |
| Healthcheck | TCP `/dev/tcp/127.0.0.1/6333`, interval 5 s, retries 20 |
| Restart | `unless-stopped` |

**Status: 🧪 infrastructure, not integrated.**

- The backend does not import a Qdrant client and makes no requests to it.
- No collections are created, no embeddings are computed, no vector search or
  rerank.
- Search is fully lexical (in-memory BM25); see
  [../backend/rag.md](../backend/rag.md).
- Qdrant is groundwork for dense search/rerank. From the containers the API
  address will be `http://qdrant:6333`, the key — `QDRANT_API_KEY`.

Qdrant data is not needed for the system to work; the volume can be cleared
without losing functionality (but this would destroy future collections, if any
appear).

---

## 4. MinerU (`mineru`)

| Parameter | Value |
| --- | --- |
| Build | [`infra/mineru/Dockerfile`](../../../infra/mineru/Dockerfile), base `${MINERU_BASE_IMAGE}` (in the example `vllm/vllm-openai:v0.30.0`), `mineru[torch]==${MINERU_VERSION}` (in the example `4.4.3`) |
| Profile | `mineru` — without the profile the service does not start |
| Port | `${MINERU_BIND}:${MINERU_PORT}:8000` (default `127.0.0.1:8001` → container `8000`) |
| Inside the network | `http://mineru:8000` |
| Command | `mineru-kit api-server --host 0.0.0.0 --port 8000` |
| Healthcheck | `curl -f http://localhost:8000/v1/health`, interval 15 s, timeout 5 s, retries 20, start 120 s |
| GPU | NVIDIA reservation, `count: all`, capability `gpu` |
| Other | `shm_size: 32gb`, `ipc: host`, `ulimits` memlock/stack |
| Restart | `unless-stopped` |

### 4.1 Image

- Self-contained: MinerU models are downloaded **at build time**
  (`mineru-kit models download --tier standard --small-backend torch
  --vlm-engine vllm`), so at runtime the weights are not pulled from the
  network.
- `MINERU_MODEL_SMALL_BACKEND=torch`, `MINERU_MODEL_VLM_ENGINE=vllm`,
  `MINERU_MODEL_SOURCE=local`.
- The first build is large (vLLM + models), needs internet and disk space. A
  ready image can be passed via `MINERU_IMAGE`.
- For the GPU, the NVIDIA Container Toolkit and `--profile mineru` are needed.

### 4.2 Interaction with the backend

- The backend uses the MinerU V1 Tasks API: `POST /v1/tasks`, `PUT` pre-signed
  upload, `GET /v1/tasks/{id}`, `GET result_url` (ZIP).
- `MINERU_API_URL` in Docker — `http://mineru:8000`; locally/externally —
  `http://localhost:8001`.
- If MinerU is not running, the API still starts; document processing will end
  `failed`, not as a service crash.
- Alternative: an external MinerU API — do not enable the profile, set
  `MINERU_API_URL` to a reachable address; `MINERU_API_KEY` — if authorization
  is enabled.

### 4.3 Limitations

- A GPU is required; on a machine without a GPU use an external MinerU or a
  ready image built on a GPU host.
- The API depends on the MinerU version; the backend is resilient to several
  output formats, but the V1 Tasks API contract was verified on the `4.4.3`
  image.
- `MINERU_TIER` is optional and passed into the task as `tier`.

---

## 5. Application services (for completeness)

| Service | Where | Role |
| --- | --- | --- |
| `api` | `backend/compose.yaml` | FastAPI, port 8000, healthcheck `/health`, volume `backend/knowledge` |
| `web` | `frontend/compose.yaml` | Next.js production image, port 3000, healthcheck from the Dockerfile |

Details — [compose.md](compose.md).

---

## 6. General operating rules

- All services have healthchecks; `api` waits for `db` and `seaweedfs` via
  `service_healthy`, but not for `mineru`/`qdrant`.
- `restart: unless-stopped` on all services.
- Bind addresses default to `127.0.0.1`: nothing is published externally until
  `*_BIND` is changed.
- Logs: `docker compose logs -f <service>`.
- Secrets — only in `.env`; not committed; see
  [../backend/configuration.md](../backend/configuration.md).

---

## 7. Needs clarification

- The claim in `infra/README.md` that `weed mini` itself creates the
  `S3_BUCKET` bucket was not verified; in the backend code the bucket is
  created via `ensure_bucket` — rely on that.
- The exact MinerU version and compatibility with the `structured_content.json`
  format depends on the image; the example pins `4.4.3`.
- Qdrant is unused; when an integration appears, collections, embedding
  dimensionality and the model will need documenting.
- GPU requirements (VRAM amount) were not measured; `shm_size: 32gb` is an
  example setting.

---

## Related documents

- [compose.md](compose.md)
- [operations.md](operations.md)
- [../backend/rag.md](../backend/rag.md)
- [../backend/data-model.md](../backend/data-model.md)
