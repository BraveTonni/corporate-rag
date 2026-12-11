English | [Русский](../../ru/backend/README.md)

# Backend — FastAPI, SQLAlchemy 2, MinerU, DeepSeek

The layered backend of the corporate RAG system: FastAPI, async SQLAlchemy 2,
Pydantic v2, PostgreSQL in Docker (SQLite locally), MinerU for document
parsing, BM25 for search and DeepSeek for grounded answers.

- HTTP contract: [api-contract.md](api-contract.md)
- Data model: [data-model.md](data-model.md)
- RAG pipeline: [rag.md](rag.md)
- Environment variables: [configuration.md](configuration.md)
- Tests and checks: [testing.md](testing.md)

---

## 1. Structure

```text
backend/
├── app/
│   ├── main.py                 # create_app, lifespan, CORS, exception handlers
│   ├── api/
│   │   ├── deps.py             # DI providers for services
│   │   ├── errors.py           # AppError -> JSON {detail, code}
│   │   ├── routes/health.py    # GET /health
│   │   └── v1/
│   │       ├── router.py
│   │       └── endpoints/knowledge.py
│   ├── core/                   # config.py, exceptions.py, logging.py
│   ├── db/                     # base.py, session.py, init_db.py
│   ├── integrations/           # llm.py, mineru.py, s3.py
│   ├── knowledge/              # storage.py, parser.py, chunking.py, search.py
│   ├── models/                 # knowledge.py
│   ├── repositories/           # knowledge.py
│   ├── schemas/                # health.py, knowledge.py
│   └── services/               # knowledge.py, knowledge_jobs.py, rag.py, retrieval.py
├── knowledge/                  # external/ and processed/ (not committed)
├── tests/                      # pytest + httpx ASGI + in-memory SQLite
├── compose.yaml                # Compose module for the API only
├── Dockerfile
├── pyproject.toml
├── uv.lock
├── .env.example                # API variables for Docker
├── .env.local.example          # local uvicorn
└── AGENTS.md                   # working rules for agents
```

Entry point: `app.main:app` (created by `create_app()`). In `lifespan` logging
is configured, the `knowledge/external` and `knowledge/processed` directories
are created, when `S3_ENABLED` the bucket is checked/created, when
`AUTO_CREATE_TABLES=true` tables are created, and on shutdown the engine is
closed.

---

## 2. Layers and rules

```mermaid
flowchart TB
    API["api/<br/>HTTP, DI, error mapping"] --> SVC["services/<br/>scenarios, transactions"]
    SVC --> REPO["repositories/<br/>SQL"]
    REPO --> MODEL["models/ + db/"]
    SVC --> INT["integrations/<br/>MinerU, LLM, S3"]
    SVC --> KNOW["knowledge/<br/>pure logic"]
    API -.-> SCHEMA["schemas/<br/>Pydantic contracts"]
```

| Layer | Rule |
| --- | --- |
| `api` | accepts the request, validates with a schema, calls a service; no SQL, no business logic |
| `services` | scenarios, transaction ownership (`commit`/`rollback`) |
| `repositories` | only SQLAlchemy queries; `flush`, but **not** `commit` |
| `models` | ORM models |
| `schemas` | Pydantic request/response contracts |
| `integrations` | external HTTP/S3 clients; provider errors must not leak out |
| `knowledge` | storage, parser, chunking, BM25; no network, DB or global settings |
| `core` | settings, domain exceptions, logging |

The rules are fixed in detail in [backend/AGENTS.md](../../../backend/AGENTS.md):
dependencies point only downward, expected errors are `AppError` subclasses,
every scenario has Pydantic schemas, new settings appear together with code.

---

## 3. Quick start

Requires Python 3.12+ and [uv](https://docs.astral.sh/uv/). CI uses Python
3.13.

```powershell
cd backend
Copy-Item .env.local.example .env
uv sync
uv run uvicorn app.main:app --reload
```

- Swagger UI: <http://localhost:8000/docs>
- ReDoc: <http://localhost:8000/redoc>
- Health: <http://localhost:8000/health>

Locally the default is SQLite `./app.db`, tables are created at startup,
`knowledge/` directories are created automatically. Document processing needs a
reachable MinerU (`MINERU_API_URL`, default `http://localhost:8001`). Without
MinerU, upload, list, search and `/ask` over already indexed documents work,
but processing a new file fails.

Running in Docker — from the repo root:

```powershell
Copy-Item infra/.env.example infra/.env
Copy-Item backend/.env.example backend/.env
Copy-Item frontend/.env.example frontend/.env
# fill in LLM_API_KEY in backend/.env
docker compose up --build
```

---

## 4. API (briefly)

All business endpoints are built from the enterprise:

```text
/api/v1/enterprises/{enterprise_id}/knowledge/...
```

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/documents` | upload a file (multipart: `file`, `title`) |
| `GET` | `/documents?offset=&limit=` | list the enterprise's documents |
| `POST` | `/documents/sync` | register files from `knowledge/external` |
| `POST` | `/documents/process-pending?limit=` | queue a batch of `uploaded` for processing |
| `GET` | `/documents/{id}` | one document |
| `DELETE` | `/documents/{id}` | delete a document and its processing results |
| `POST` | `/documents/{id}/process` | process a document in the background |
| `POST` | `/search` | find chunks (BM25) |
| `POST` | `/ask` | grounded answer with citations |

Utility: `GET /health`, `GET /`. Full schemas, error codes and curl examples —
in [api-contract.md](api-contract.md).

`enterprise_id` is a slug `^[a-zA-Z0-9][a-zA-Z0-9_-]*$`, 1–64 characters, e.g.
`acme`, `north`, `neft-south`. A document uploaded for one enterprise is not
reachable by id for another: all queries are filtered by `enterprise_id` in
SQL.

---

## 5. What is implemented

| Block | Status | Where |
| --- | --- | --- |
| Document CRUD | ✅ | `services/knowledge.py`, `repositories/knowledge.py` |
| SHA-256 deduplication within an enterprise | ✅ | `UNIQUE (enterprise_id, content_hash)`, `409` |
| MinerU V1 Tasks API (create → upload → poll → download) | ✅ | `integrations/mineru.py` |
| Safe ZIP unpacking | ✅ | `knowledge/storage.py` |
| Parsing `structured_content.json` / `content_list` / Markdown | ✅ | `knowledge/parser.py` |
| Chunking with overlap | ✅ | `knowledge/chunking.py` |
| BM25 (ru/en, Snowball) | ✅ | `knowledge/search.py` |
| Grounded DeepSeek answer with refusal | ✅ | `services/rag.py`, `integrations/llm.py` |
| S3 durable copies (optional) | ✅ | `integrations/s3.py` |
| Background processing | 🟡 | `services/knowledge_jobs.py`, FastAPI `BackgroundTasks` |
| Enterprise isolation | 🟡 | SQL filter exists, no authentication |
| Group mode | ⛔ | absent |
| History/feedback/settings | ⛔ | absent |
| SSE streaming | ⛔ | absent |
| Document chunks, enterprise directory | ⛔ | absent |
| Qdrant/vector search | ⛔ | Qdrant is not connected |
| Alembic migrations | ⛔ | tables created via `create_all` |

---

## 6. Logging and errors

- Logging is configured by `app/core/logging.py` according to `LOG_LEVEL`.
- LLM prompts and answers are not logged in full; lengths, document ids, status
  and duration are allowed.
- Expected errors are `AppError` subclasses (`app/core/exceptions.py`) and are
  returned as `{"detail": "...", "code": "..."}`.
- FastAPI validation errors are the standard `422` with a `detail` array.
- MinerU/LLM/S3 errors are wrapped into safe messages without URLs, keys or the
  provider response body.

Codes and their sources — in [api-contract.md](api-contract.md).

---

## 7. Tests and checks

```powershell
cd backend
uv run pytest
uv run pyright
uv run ruff check .
uv run ruff format --check .
```

Pyright — `strict` for the `app` directory; Ruff — `E`, `W`, `F`, `I`, `B`,
`UP`, `E501`, line-length 100. Tests use in-memory SQLite, a temporary
`knowledge/` directory, fake LLM/S3/MinerU and never touch the network.
Details: [testing.md](testing.md).

---

## 8. Before production

The current implementation is a hackathon one. Before production, at minimum:

- add authentication and per-enterprise authorization (currently `enterprise_id`
  is not verified);
- replace `AUTO_CREATE_TABLES=true` and `Base.metadata.create_all()` with
  Alembic;
- move background processing to a queue (Celery/ARQ) with retries and restart
  recovery;
- restrict `CORS_ORIGINS` and `API_BIND` to the specific environment;
- replace in-memory BM25 with pgvector/a search engine for large volumes;
- configure secret rotation, DB and S3 backups.

---

## Related documents

- [api-contract.md](api-contract.md)
- [data-model.md](data-model.md)
- [rag.md](rag.md)
- [configuration.md](configuration.md)
- [testing.md](testing.md)
- [../architecture.md](../architecture.md)
