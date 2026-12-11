English | [Русский](../../ru/infrastructure/compose.md)

# Docker Compose

The stack is assembled modularly: the root `compose.yaml` includes three
independent modules via `include`, each with its own compose file and
`.env.example`. CI checks the same set of files (`docker compose config`).

```text
compose.yaml                  # root orchestrator (include)
├── infra/compose.yaml        # PostgreSQL, SeaweedFS, Qdrant, MinerU
├── backend/compose.yaml      # FastAPI API
└── frontend/compose.yaml     # Next.js web
```

---

## 1. Root `compose.yaml`

```yaml
name: corporate-rag
include:
  - path: infra/compose.yaml
    project_directory: infra
    env_file: [infra/.env]
  - path: backend/compose.yaml
    project_directory: backend
    env_file: [infra/.env, backend/.env]
  - path: frontend/compose.yaml
    project_directory: frontend
    env_file: [frontend/.env]
```

Consequences:

- one project `corporate-rag`, a shared network and a shared namespace of
  services;
- the `api`, `web` services see `db`, `seaweedfs`, `qdrant`, `mineru` by name;
- `backend/compose.yaml` substitutes `POSTGRES_*` and `S3_*` from
  `infra/.env`, so a root run needs **all three** env files;
- modular compose files can be run separately, but then the variables must be
  set in the module's local `.env` (see caveats).

Requires a Docker Compose with `include` support (modern Compose v2).

---

## 2. Services

```mermaid
flowchart TB
    subgraph Compose["project corporate-rag"]
        DB["db<br/>PostgreSQL 17"]
        SW["seaweedfs<br/>S3 :8333"]
        QD["qdrant<br/>:6333/:6334"]
        MU["mineru<br/>:8000 (profile)"]
        API["api<br/>:8000"]
        WEB["web<br/>:3000"]
    end
    API -->|depends healthy| DB
    API -->|depends healthy| SW
    API -->|HTTP + GPU profile| MU
    API -.->|not connected| QD
    WEB -.->|still mock| API
```

### 2.1 `infra` — `db`, `seaweedfs`, `qdrant`, `mineru`

| Service | Image/build | Ports | Volume | Healthcheck |
| --- | --- | --- | --- | --- |
| `db` | `${POSTGRES_IMAGE}` (example: `postgres:17-alpine`) | not published | `./db/data/pgdata:/var/lib/postgresql/data`, `./db/init:/docker-entrypoint-initdb.d:ro` | `psql -U $POSTGRES_USER -d $POSTGRES_DB -tAc 'select 1'`, 5/5/10 |
| `seaweedfs` | `${SEAWEEDFS_IMAGE}`, `weed mini -dir=/data` | `${S3_BIND}:${S3_PORT}:8333` | `./seaweedfs/data:/data` | `nc -z 127.0.0.1 8333`, 5/3/20, start 10 |
| `qdrant` | `${QDRANT_IMAGE}` | `${QDRANT_BIND}:${QDRANT_HTTP_PORT}:6333`, `...:${QDRANT_GRPC_PORT}:6334` | `./qdrant/data:/qdrant/storage` | TCP `/dev/tcp/127.0.0.1/6333`, 5/3/20, start 10 |
| `mineru` | build `./mineru` (`MINERU_VERSION`, `MINERU_BASE_IMAGE`) | `${MINERU_BIND}:${MINERU_PORT}:8000` | none | `curl /v1/health`, 15/5/20, start 120; `mineru` profile; GPU reservation |

`mineru` is enabled only by the profile:

```powershell
docker compose --profile mineru up --build
```

It needs an NVIDIA GPU and the NVIDIA Container Toolkit; `shm_size: 32gb`,
`ipc: host`, `ulimits` for the models are set.

### 2.2 `backend` — `api`

| Parameter | Value |
| --- | --- |
| build | `backend/Dockerfile` |
| image | `${API_IMAGE}` (`pull_policy: build` — the image is local only) |
| port | `${API_BIND}:${API_PORT}:8000` |
| env | `APP_ENV`, `DEBUG`, `DATABASE_URL` (assembled from `POSTGRES_*`), `AUTO_CREATE_TABLES`, `CORS_ORIGINS`, `KNOWLEDGE_*`, `S3_*`, `MINERU_*`, `RAG_*`, `LLM_*` |
| volume | `./knowledge:/app/knowledge` |
| depends | `db: service_healthy`, `seaweedfs: service_healthy` |
| healthcheck | `python -c "urllib.request.urlopen('http://127.0.0.1:8000/health')"`, 10/5/5, start 10 |
| restart | `unless-stopped` |

The API does **not** depend on `mineru` and `qdrant`: the application starts
without them. If MinerU is not running, document processing fails later, not at
startup.

### 2.3 `frontend` — `web`, `dev`, `prod`

| Service | Profile | Build target | Port | Notes |
| --- | --- | --- | --- | --- |
| `web` | — (always) | `prod` | `${FRONTEND_BIND}:${FRONTEND_PORT}:3000` | production image |
| `dev` | `dev` | `dev` | the same port | bind mount `.:/app`, anonymous `node_modules`/`.next`, `WATCHPACK_POLLING=true` |
| `prod` | `prod` | `prod` | the same port | explicit prod profile |

```powershell
docker compose up --build                       # web (prod target)
docker compose --profile dev up --build         # hot reload
docker compose --profile prod up --build        # prod profile
```

> `web` has no profile, while `dev`/`prod` use the same port 3000. With a
> profile activated, `web` and the profiled service may conflict over the port.
> For local development `npm run dev` in `frontend/` is more reliable. This
> needs checking when the compose is reworked.

---

## 3. Env files

| File | Template | What it configures |
| --- | --- | --- |
| `infra/.env` | [`infra/.env.example`](../../../infra/.env.example) | images, ports, PostgreSQL, S3, Qdrant, MinerU |
| `backend/.env` | [`backend/.env.example`](../../../backend/.env.example) | API, DeepSeek, RAG, MinerU, S3 feature flag |
| `backend/.env.local` | [`backend/.env.local.example`](../../../backend/.env.local.example) | local uvicorn without Docker |
| `frontend/.env` | [`frontend/.env.example`](../../../frontend/.env.example) | frontend image, bind and port |

The root orchestrator reads all three. `backend/.env.example` does **not**
contain `POSTGRES_*` or S3 keys — they come from `infra/.env` on a root run.

Preparation:

```sh
just bootstrap
# fill in LLM_API_KEY in backend/.env
```

`.env` files are not committed. Real secrets — only locally / in a secret
manager; see [../backend/configuration.md](../backend/configuration.md).

---

## 4. Default ports

| Service | Host | Container | Variables |
| --- | --- | --- | --- |
| API | `127.0.0.1:8000` | `8000` | `API_BIND`, `API_PORT` |
| Frontend | `127.0.0.1:3000` | `3000` | `FRONTEND_BIND`, `FRONTEND_PORT` |
| SeaweedFS S3 | `127.0.0.1:8333` | `8333` | `S3_BIND`, `S3_PORT` |
| Qdrant HTTP | `127.0.0.1:6333` | `6333` | `QDRANT_BIND`, `QDRANT_HTTP_PORT` |
| Qdrant gRPC | `127.0.0.1:6334` | `6334` | `QDRANT_BIND`, `QDRANT_GRPC_PORT` |
| MinerU | `127.0.0.1:8001` | `8000` | `MINERU_BIND`, `MINERU_PORT` |
| PostgreSQL | not published | `5432` | inside the network only |

To expose services to the network, change `*_BIND` to `0.0.0.0` deliberately:
the services have no authentication (except the S3/Qdrant keys), and the API is
open without auth.

---

## 5. Starting and stopping

One command from the repo root creates the missing env files from the
templates and runs `docker compose up -d --build`:

```sh
just up
```

With MinerU (GPU):

```sh
just up-mineru
```

Equivalent explicit commands:

```powershell
# the whole stack (without MinerU)
docker compose up --build

# with MinerU (GPU)
docker compose --profile mineru up --build

# infrastructure only
cd infra
Copy-Item .env.example .env
docker compose up -d

# stop
docker compose down

# stop and remove containers (bind data stays)
docker compose down -v
```

Checking the configuration without starting (as in CI):

```powershell
Copy-Item infra/.env.example infra/.env -Force
Copy-Item backend/.env.example backend/.env -Force
Copy-Item frontend/.env.example frontend/.env -Force
docker compose -f compose.yaml config > $null
docker compose -f compose.yaml --profile mineru config > $null
```

---

## 6. Data and volumes

| Data | Host path | Comment |
| --- | --- | --- |
| PostgreSQL | `infra/db/data/pgdata/` | bind mount; deletion is irreversible |
| SeaweedFS | `infra/seaweedfs/data/` | S3 objects |
| Qdrant | `infra/qdrant/data/` | not used by the application |
| Knowledge | `backend/knowledge/external`, `backend/knowledge/processed` | bind mount into `/app/knowledge` |

`docker compose down -v` does not delete bind data; it must be removed
manually and deliberately. Backup/reset — in
[operations.md](operations.md).

---

## 7. Caveats

1. **Three env files are required for a root run.** Without `backend/.env` or
   `frontend/.env` compose cannot substitute the variables; `just bootstrap`
   (or `just up`) creates them from the templates automatically.
2. **Running the backend module standalone** requires `POSTGRES_*` and `S3_*`
   in `backend/.env`: the compose module references them although the template
   does not contain them.
3. **MinerU is not in depends_on.** The API starts without it; a processing
   error shows up as `failed` on the document.
4. **Frontend profiles share port 3000** — a `web` + `dev` conflict is
   possible.
5. **Qdrant starts but is not connected** to the backend; it is groundwork.
6. **Docs-only changes run no CI**: the workflow path filters do not include
   `docs/**`; see [../ci-cd.md](../ci-cd.md).
7. **Local tags are not pulled from a registry.** `api`, `web`/`prod` and
   `mineru` are built under the `${API_IMAGE}`, `${FRONTEND_IMAGE}`,
   `${MINERU_IMAGE}` tags (by default `*:local`). These services have
   `pull_policy: build`, otherwise Compose first tries to download the image
   from Docker Hub and prints
   `pull access denied ... repository does not exist` before building.
8. **Image versions** come from `infra/.env` (`POSTGRES_IMAGE`,
   `SEAWEEDFS_IMAGE`, `QDRANT_IMAGE`, `MINERU_*`) and are updated by
   Dependabot.

---

## Related documents

- [services.md](services.md)
- [operations.md](operations.md)
- [../backend/configuration.md](../backend/configuration.md)
- [../ci-cd.md](../ci-cd.md)
