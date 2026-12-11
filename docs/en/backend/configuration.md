English | [Русский](../../ru/backend/configuration.md)

# Configuration

Backend settings are read by `pydantic-settings` from environment variables and
the `.env` file (`backend/app/core/config.py`). The source of truth is the
code; the values in the tables below are **code defaults** unless stated
otherwise. Examples for Docker and local runs live in
[`backend/.env.example`](../../../backend/.env.example) and
[`backend/.env.local.example`](../../../backend/.env.local.example).

---

## 1. How settings are read

- Variable names are **case-insensitive**: `LLM_MODEL` and `llm_model` are the
  same thing.
- Environment variables take priority over `.env`.
- `.env` is looked up in the current working directory (locally —
  `backend/.env`).
- Extra variables are ignored (`extra="ignore"`).
- Empty strings for optional string settings are treated as `None`
  (`MINERU_API_URL=`, `LLM_API_KEY=` etc.).
- Lists are set as a JSON array, e.g.
  `CORS_ORIGINS='["http://localhost:3000"]'`.
- Settings are loaded once at import (`@lru_cache`), so after changing `.env`
  the process must be restarted.

---

## 2. Application and HTTP

| Variable | Code default | Purpose |
| --- | --- | --- |
| `APP_NAME` | `Hackathon API` | application name in `/health` and OpenAPI |
| `APP_VERSION` | `0.1.0` | application version |
| `APP_ENV` | `local` | one of `local`, `test`, `docker`, `production` |
| `DEBUG` | `false` | FastAPI debug mode and SQLAlchemy SQL logs |
| `LOG_LEVEL` | `INFO` | root logging level |
| `API_V1_PREFIX` | `/api/v1` | API version prefix |
| `CORS_ORIGINS` | `["http://localhost:3000", "http://127.0.0.1:3000", "http://localhost:5173", "http://127.0.0.1:5173"]` | JSON array of allowed origins |
| `DATABASE_URL` | `sqlite+aiosqlite:///./app.db` | async SQLAlchemy DSN |
| `AUTO_CREATE_TABLES` | `true` | create tables at startup |

> **CORS and the frontend.** The frontend runs on `http://localhost:3000`; this
> origin is already included in the default and in `.env.example`. For
> additional domains add them to `CORS_ORIGINS`.

---

## 3. Knowledge base and MinerU

| Variable | Code default | Constraints | Purpose |
| --- | --- | --- | --- |
| `KNOWLEDGE_DIR` | `./knowledge` | path | root of `external/` and `processed/` |
| `KNOWLEDGE_MAX_UPLOAD_BYTES` | `52428800` (50 MiB) | 1024 … 524 288 000 | maximum upload size |
| `KNOWLEDGE_CHUNK_SIZE` | `1200` | 200 … 8000 | chunk size in characters |
| `KNOWLEDGE_CHUNK_OVERLAP` | `200` | 0 … 2000, **< chunk_size** | chunk overlap |
| `MINERU_API_URL` | `http://localhost:8001` | string/empty | MinerU V1 API; empty → processing `503` |
| `MINERU_API_KEY` | `None` | string/empty | MinerU bearer key |
| `MINERU_TIER` | `None` | string/empty | optional `tier` in the MinerU task |
| `MINERU_TIMEOUT_SECONDS` | `900` | float | overall processing timeout |
| `MINERU_POLL_INTERVAL_SECONDS` | `2.0` | float | polling interval |

Startup validation: `overlap < chunk_size`, otherwise the application will not
start with `ValueError "KNOWLEDGE_CHUNK_OVERLAP must be smaller than
KNOWLEDGE_CHUNK_SIZE"`.

`KNOWLEDGE_DIR` is mounted in Docker as `/app/knowledge`.

---

## 4. S3 (SeaweedFS)

| Variable | Code default | Purpose |
| --- | --- | --- |
| `S3_ENABLED` | `false` | enables durable storage |
| `S3_ENDPOINT_URL` | `http://localhost:8333` | S3 endpoint |
| `S3_ACCESS_KEY` | `None` | access key |
| `S3_SECRET_KEY` | `None` | secret key |
| `S3_BUCKET` | `corporate-rag` | bucket |
| `S3_REGION` | `us-east-1` | region (SeaweedFS-friendly) |

If `S3_ENABLED=true`, `S3_ENDPOINT_URL`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`,
`S3_BUCKET` are required at startup; otherwise a `ValueError` listing the
missing settings. Empty strings count as missing.

In Docker the shared `S3_*` and `POSTGRES_*` come from `infra/.env`, while
`S3_ENABLED`/`S3_ENDPOINT_URL` come from `backend/.env`. When running the
backend module standalone, set all variables yourself.

---

## 5. Retrieval and LLM (DeepSeek)

| Variable | Code default | Constraints | Purpose |
| --- | --- | --- | --- |
| `RAG_TOP_K` | `8` | 1 … 30 | chunks in the context by default |
| `RAG_MAX_CHUNKS_PER_DOCUMENT` | `3` | 1 … 10 | limit of chunks of one document |
| `RAG_MIN_SCORE` | `0.01` | ≥ 0 | minimum BM25 score |
| `VECTOR_SEARCH_ENABLED` | `true` | bool | hybrid retrieval stage toggle |
| `QDRANT_URL` | `http://localhost:6333` | string/empty | Qdrant HTTP endpoint |
| `QDRANT_API_KEY` | `None` | string/empty | sent as the `api-key` header |
| `QDRANT_COLLECTION` | `knowledge_chunks` | string | collection with chunk vectors |
| `EMBEDDINGS_PROVIDER` | `auto` | auto/api/local/off | embedding backend; `api` requires base URL + model |
| `EMBEDDINGS_BASE_URL` | `None` | string/empty | OpenAI-compatible embeddings endpoint |
| `EMBEDDINGS_API_KEY` | `None` | string/empty | embeddings provider key |
| `EMBEDDINGS_MODEL` | `None` | string/empty | embeddings model name |
| `EMBEDDINGS_DIM` | `384` | 64 … 4096 | local hashing embedder dimensionality |
| `EMBEDDINGS_TIMEOUT_SECONDS` | `30` | > 0 | embeddings request timeout |
| `RAG_RERANKER` | `heuristic` | none/heuristic/llm | reranker of the fused candidate pool |
| `RAG_RERANK_CANDIDATES` | `20` | 1 … 100 | pool size passed to the reranker |
| `LLM_BASE_URL` | `None` | string/empty | OpenAI-compatible base URL |
| `LLM_API_KEY` | `None` | string/empty | provider key |
| `LLM_MODEL` | `None` | string/empty | model name |
| `LLM_TIMEOUT_SECONDS` | `60` | > 0 | request timeout |
| `LLM_TEMPERATURE` | `0.1` | 0 … 2 | temperature |
| `LLM_MAX_TOKENS` | `1200` | 128 … 8192 | maximum answer tokens |

> **Documentation vs code discrepancy.** `backend/README.md` states the default
> `LLM_BASE_URL=https://api.deepseek.com/v1`, but in `config.py` the default is
> `None`. `backend/.env.example` and `.env.local.example` set DeepSeek
> explicitly. Without `.env`, `/ask` with context returns
> `503 LLM is not configured`.

For DeepSeek use:

```text
LLM_BASE_URL=https://api.deepseek.com/v1
LLM_MODEL=deepseek-chat
```

The `LLM_API_KEY` key is issued separately and is **never committed**.

---

## 6. Compose variables (not read by `Settings` directly)

These variables are used by Docker Compose for substitution into services:

| Variable | Where | Purpose |
| --- | --- | --- |
| `API_IMAGE` | `backend/.env` | API image name |
| `API_BIND` | `backend/.env` | API publish address (`127.0.0.1`) |
| `API_PORT` | `backend/.env` | API host port (8000) |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | `infra/.env` | PostgreSQL and the API DSN |
| `POSTGRES_IMAGE` | `infra/.env` | PostgreSQL image |
| `SEAWEEDFS_IMAGE` | `infra/.env` | SeaweedFS image |
| `S3_BIND` / `S3_PORT` | `infra/.env` | S3 API publishing |
| `S3_ACCESS_KEY` / `S3_SECRET_KEY` / `S3_BUCKET` / `S3_REGION` | `infra/.env` | shared S3 settings |
| `QDRANT_IMAGE`, `QDRANT_BIND`, `QDRANT_HTTP_PORT`, `QDRANT_GRPC_PORT`, `QDRANT_API_KEY` | `infra/.env` | Qdrant (not used by the application) |
| `MINERU_IMAGE`, `MINERU_BASE_IMAGE`, `MINERU_VERSION`, `MINERU_BIND`, `MINERU_PORT`, `MINERU_MODEL_SOURCE` | `infra/.env` | MinerU build/run |
| `FRONTEND_IMAGE`, `FRONTEND_BIND`, `FRONTEND_PORT` | `frontend/.env` | frontend |

The full picture — in [infrastructure/compose.md](../infrastructure/compose.md).

---

## 7. Secrets

Secrets include at least:

- `LLM_API_KEY` — the DeepSeek key;
- `MINERU_API_KEY` — if MinerU authorization is enabled;
- `S3_ACCESS_KEY`, `S3_SECRET_KEY`;
- `POSTGRES_PASSWORD`;
- `QDRANT_API_KEY`.

Rules:

1. Real values only in local `.env` files, which are not committed (`.env` and
   `.env.*` in `.gitignore`, except `*.example`).
2. Only empty values or dev placeholders are allowed in the repository in
   `*.example`; they are replaced before shared deployments.
3. Secrets are not logged and not returned by the API; provider response bodies
   do not appear in errors.
4. For production use a secret manager / CI secrets, not `.env` in git.

---

## 8. Startup validation: checklist

The application will not start if:

- `KNOWLEDGE_CHUNK_OVERLAP >= KNOWLEDGE_CHUNK_SIZE`;
- `S3_ENABLED=true` and endpoint/access/secret/bucket are not set;
- the `APP_ENV` value is not among `local|test|docker|production`;
- numeric values are out of bounds (Pydantic `Field(ge/le)`);
- `KNOWLEDGE_MAX_UPLOAD_BYTES`, `RAG_*`, `LLM_*` are outside their ranges.

Checking the configuration without starting the application:

```powershell
cd backend
uv run python -c "from app.core.config import settings; print(settings.model_dump())"
```

Do not run this command with real secrets in a shared log: `model_dump()` will
print `LLM_API_KEY` and the S3 keys too.

---

## 9. Needs clarification

- The `LLM_*` defaults in the README and the code disagree (see §5).
- `MINERU_API_URL` defaults to non-empty (`http://localhost:8001`), so the
  processing endpoints do not return `503` even when MinerU is not running; the
  error shows up later as a `failed` document.
- `CORS_ORIGINS` by default includes `http://localhost:3000` and the dev port
  `5173`.
- `APP_VERSION` is not set in the compose files and stays `0.1.0`.

---

## Related documents

- [README.md](README.md)
- [api-contract.md](api-contract.md)
- [rag.md](rag.md)
- [../infrastructure/compose.md](../infrastructure/compose.md)
