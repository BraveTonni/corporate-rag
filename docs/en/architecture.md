English | [Русский](../ru/architecture.md)

# Architecture

This document describes the system as a whole: what it consists of, how the
components interact, where data is stored, and which of the declared features
are actually implemented. Layer details — in [backend/README.md](backend/README.md),
contract — in [backend/api-contract.md](backend/api-contract.md),
infrastructure — in [infrastructure/services.md](infrastructure/services.md).

---

## 1. The system in one paragraph

A corporate RAG system: the user uploads enterprise documents, the backend
stores the originals, sends them to MinerU, safely unpacks the result, splits
the text into chunks and indexes them in PostgreSQL. When asked a question, the
system finds relevant chunks with lexical BM25 search isolated per enterprise,
substitutes them into the prompt and asks DeepSeek to answer strictly from the
context with `[n]` citations. If there is no context, the API honestly refuses
without calling the LLM.

---

## 2. Context and boundaries

```mermaid
flowchart LR
    User["User<br/>browser"] -->|"HTTP :3000"| FE["Frontend<br/>Next.js 16<br/>(mock engine)"]
    User -->|"HTTP :8000 /docs"| API["Backend API<br/>FastAPI"]
    FE -.->|"NOT connected yet"| API

    API -->|"SQLAlchemy async"| DB[("PostgreSQL 17<br/>knowledge_*")]
    API -->|"boto3, S3 API :8333"| S3[("SeaweedFS<br/>external/, processed/")]
    API -->|"HTTP V1 Tasks API"| MinerU["MinerU<br/>:8000 inside the network"]
    API -->|"HTTPS chat completions"| LLM["DeepSeek<br/>api.deepseek.com"]

    API -.->|"not used"| QD[("Qdrant<br/>:6333 / :6334")]
```

In the diagram, solid arrows are real calls in the code, dashed lines are
groundwork or unfinished integration. The frontend currently works autonomously
on the mock engine and makes no network requests to the API.

**External dependencies of the backend:**

| Dependency | Required? | Purpose |
| --- | --- | --- |
| PostgreSQL / SQLite | required | documents and chunks |
| MinerU API | required for processing, not for startup | parsing PDF/DOCX/XLSX/PPTX/HTML/MD/TXT |
| DeepSeek (OpenAI-compatible) | required for `/ask` when context exists | answer generation |
| S3 (SeaweedFS) | optional (`S3_ENABLED`) | durable copies of originals and MinerU ZIPs |
| Qdrant | not used | groundwork for vector search |

---

## 3. Components

### 3.1 Frontend

Next.js 16 (App Router) + React 19 + TypeScript + Tailwind v4 + HeroUI.
Four routes: `/` (chat), `/sources` (knowledge base), `/sources/[id]`
(document), `/settings` (settings). The whole data layer is isolated in
`frontend/lib/api.ts` and implemented as a **mock engine**: real `.md`/`.txt`
splitting, local lexical search with IDF, honest refusal, simulated indexing
queue and streaming. State — React Context + `useReducer` + persist in
`localStorage`. Demo corpus: 9 documents across the `group`, `north`, `south`,
`logistics`, `service` enterprises.

Details: [frontend/README.md](frontend/README.md).

### 3.2 Backend API

The FastAPI application `backend/app/main.py`, prefix `/api/v1`, CORS, domain
error handler. Layers:

```mermaid
flowchart TB
    API["api/<br/>routes, DI, errors"] --> SVC["services/<br/>scenarios, transactions"]
    SVC --> REPO["repositories/<br/>SQLAlchemy queries"]
    REPO --> MODEL["models/<br/>ORM"]
    MODEL --> DB[("db/<br/>engine, session, Base")]
    SVC --> INT["integrations/<br/>MinerU, LLM, S3"]
    SVC --> KNOW["knowledge/<br/>storage, parser, chunking, BM25"]
    API -.-> SCHEMA["schemas/<br/>Pydantic contracts"]
```

Dependency rule: `api → services → repositories → models/db`; external HTTP
calls only through `integrations/`; `knowledge/` is pure logic without network
or DB. Details: [backend/README.md](backend/README.md).

### 3.3 Storage

| Storage | What it stores | Who writes |
| --- | --- | --- |
| PostgreSQL | `knowledge_documents`, `knowledge_chunks` | backend via SQLAlchemy |
| `knowledge/external/` (local) | working cache of originals | backend |
| `knowledge/processed/` (local) | unpacked MinerU result | backend |
| SeaweedFS S3 | durable copies of `external/**`, `processed/<id>/mineru.zip` | backend when `S3_ENABLED=true` |
| Qdrant | nothing (not connected) | — |

Local `knowledge/` is a cache; S3 is the durable layer. If an original is lost
from the cache, the backend tries to restore it from S3. Details:
[backend/data-model.md](backend/data-model.md), [backend/rag.md](backend/rag.md).

---

## 4. Data flows

### 4.1 Ingestion: upload → chunks

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant API as Backend API
    participant FS as knowledge/
    participant S3 as SeaweedFS
    participant M as MinerU
    participant DB as PostgreSQL

    C->>API: POST /documents (multipart)
    API->>API: validate enterprise_id, size, extension
    API->>FS: external/<enterprise>/<sha256>_<file>
    API->>S3: put external/...
    API->>DB: INSERT knowledge_documents (status=uploaded)
    API-->>C: 201 {"document": ...}

    C->>API: POST /documents/{id}/process
    API->>DB: status=processing
    API-->>C: 202 (background task)
    API->>M: create task → upload → poll → download ZIP
    M-->>API: ZIP
    API->>FS: safe unpack processed/<id>/mineru/
    API->>API: extract_blocks → chunk_blocks
    API->>DB: DELETE+INSERT chunks, status=processed, chunk_count
    API->>S3: put processed/<id>/mineru.zip
```

Alternative inputs: `POST /documents/sync` registers files already lying in the
root of `knowledge/external/`; `POST /documents/process-pending` queues a batch
of `uploaded` documents. Processing runs via FastAPI `BackgroundTasks` inside
the API process, without an external queue.

### 4.2 Query: search and answer

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant API as Backend API
    participant DB as PostgreSQL
    participant BM as BM25 (in memory)
    participant LLM as DeepSeek

    C->>API: POST /search {query, top_k?, document_ids?}
    API->>DB: SELECT chunks WHERE enterprise_id = ...
    API->>BM: build index, rank
    BM-->>API: top-K chunks (per-document limit)
    API-->>C: 200 results[]

    C->>API: POST /ask {question, top_k?, document_ids?}
    API->>DB: SELECT chunks WHERE enterprise_id = ...
    API->>BM: rank
    alt no chunks
        API-->>C: 200 insufficient=true (LLM is not called)
    else context exists
        API->>LLM: system + user (chunks [1..n])
        LLM-->>API: text with [n] or INSUFFICIENT_INFORMATION
        API-->>C: 200 answer, sources, insufficient
    end
```

Search is **lexical**: BM25 over normalized Russian/English tokens, no
embeddings. `score` is raw BM25, not normalized to 0..1. Details:
[backend/rag.md](backend/rag.md).

---

## 5. Backend: layers and responsibility

| Layer | Directory | Responsibility |
| --- | --- | --- |
| HTTP | `app/api/` | routes, DI (`deps.py`), mapping `AppError → JSON` |
| Bounded context | `app/api/v1/endpoints/knowledge.py` | documents, search, RAG |
| Services | `app/services/` | scenarios, transactions (`commit`/`rollback`), background job functions |
| Repositories | `app/repositories/` | SQLAlchemy queries, `flush`, no `commit` |
| Models | `app/models/` | ORM models |
| Schemas | `app/schemas/` | Pydantic API contracts |
| DB | `app/db/` | engine, `async_sessionmaker`, `Base`, `init_db` |
| Integrations | `app/integrations/` | MinerU, LLM, S3 |
| Knowledge | `app/knowledge/` | storage, parser, chunking, BM25 |
| Core | `app/core/` | settings, exceptions, logging |

The service owns the transaction; a repository only calls `flush`. A route
never runs SQL and contains no business logic. This is fixed in
[backend/AGENTS.md](../../backend/AGENTS.md).

---

## 6. Deployment

```mermaid
flowchart TB
    subgraph Host["Host (Docker Compose project corporate-rag)"]
        subgraph Net["compose network"]
            DB["db<br/>postgres:17-alpine"]
            SW["seaweedfs<br/>weed mini :8333"]
            QD["qdrant :6333/:6334"]
            MU["mineru :8000<br/>(profile mineru)"]
            API["api :8000"]
            WEB["web :3000"]
        end
        V1["./infra/db/data/pgdata"]
        V2["./infra/seaweedfs/data"]
        V3["./infra/qdrant/data"]
        V4["./backend/knowledge"]
        DB --- V1
        SW --- V2
        QD --- V3
        API --- V4
    end
    API --> DB
    API --> SW
    API --> MU
    API -.-> QD
    WEB -.-> API
```

- The root `compose.yaml` assembles three modules: `infra/`, `backend/`,
  `frontend/`; see [infrastructure/compose.md](infrastructure/compose.md).
- `docker compose up` starts `db`, `seaweedfs`, `qdrant`, `api`, `web`.
- MinerU is enabled by the `mineru` profile and requires an NVIDIA GPU.
- Default ports: API `127.0.0.1:8000`, frontend `127.0.0.1:3000`, SeaweedFS
  `127.0.0.1:8333`, Qdrant `127.0.0.1:6333/6334`, MinerU `127.0.0.1:8001`.

---

## 7. What is implemented, partial, and missing

| Capability | Status | Comment |
| --- | --- | --- |
| Upload, list, delete documents | ✅ | `/documents` endpoints |
| Register files from `knowledge/external` | ✅ | `/documents/sync`, only the flat root of `external/` |
| Processing via MinerU | ✅ | background tasks, statuses `uploaded → processing → processed/failed` |
| Safe ZIP unpacking | ✅ | protection against path traversal and symlinks, size and file-count limits |
| Text extraction and chunking | ✅ | priority `structured_content.json` → `content_list` → Markdown |
| BM25 search | ✅ | Snowball stemming ru/en, stop words, per-document chunk limit |
| Grounded DeepSeek answer | ✅ | strictly from context, refusal marker, `insufficient` |
| Per-enterprise isolation | 🟡 | SQL filter exists; no authentication or permission checks |
| S3 durable storage | ✅ | enabled by `S3_ENABLED`; when S3 is unavailable, upload returns `502` |
| Background processing | 🟡 | `BackgroundTasks` in the API process; no queue, retries, or restart recovery |
| Group mode (all enterprises) | ⛔ | absent on the backend |
| Chat history, feedback, server-side settings | ⛔ | only frontend `localStorage` |
| SSE streaming of the answer | ⛔ | `/ask` returns the finished JSON; the frontend simulates streaming |
| Enterprise list | ⛔ | no endpoint; the slug is chosen by the client |
| Document chunk list | ⛔ | no endpoint; `chunk_id` only in `/search` |
| Normalized score 0..1 | ⛔ | raw BM25 is returned |
| Vector search / rerank on Qdrant | ⛔ | Qdrant is up but not connected |
| Authentication/authorization | ⛔ | absent |
| Alembic migrations | ⛔ | tables are created by `Base.metadata.create_all` at startup |
| Frontend ↔ backend | ⛔ | the frontend runs on the mock engine, no network calls |

---

## 8. Decisions and trade-offs

1. **BM25 instead of vector search.** Simple, explainable, requires no external
   infrastructure, and works on Russian/English after stemming. The downside —
   synonyms and paraphrases are found worse than with embeddings; the index is
   built in memory on every request over all chunks of the enterprise.
2. **Qdrant as groundwork.** The service is started in `infra/` so that dense
   search and rerank can be added later without changing the compose structure;
   the application does not use it yet.
3. **S3 is optional.** Local development works without SeaweedFS; in Docker, S3
   is enabled and stores durable copies. Local `knowledge/` is a cache.
4. **Background processing via `BackgroundTasks`.** Enough for a hackathon and
   demo; no persistent queue, retries, or worker distribution.
5. **`enterprise_id` in the path.** A simple multitenancy model without an
   enterprises table: the slug is validated by regex and stored as a string on
   documents and chunks. Real authorization is the next step.
6. **Documentation is part of the repository.** API/schema/env/compose changes
   must update `docs/` in the same PR.

---

## 9. Needs clarification

- `backend/README.md` in the variables table states the default
  `LLM_BASE_URL = https://api.deepseek.com/v1`, but in the code
  `app/core/config.py` the default is `None`; the DeepSeek URL is set in
  `.env.example`. The source of truth is the code; see
  [backend/configuration.md](backend/configuration.md).
- `frontend/notes/12-backend-integration.md` refers to commit `2e1ef93` as the
  backend state; the current code was verified at commit `648da1a` (the
  documentation was merged into `main` in merge commit `c586550`). The
  documentation is reconciled with `648da1a`.
- CORS by default allows `http://localhost:5173`, while the frontend runs on
  `http://localhost:3000`; for real integration, `CORS_ORIGINS` needs port
  3000. This is noted in [frontend/integration.md](frontend/integration.md).

---

## Related documents

- [backend/README.md](backend/README.md)
- [backend/api-contract.md](backend/api-contract.md)
- [backend/data-model.md](backend/data-model.md)
- [backend/rag.md](backend/rag.md)
- [frontend/README.md](frontend/README.md)
- [frontend/integration.md](frontend/integration.md)
- [infrastructure/compose.md](infrastructure/compose.md)
- [ci-cd.md](ci-cd.md)
