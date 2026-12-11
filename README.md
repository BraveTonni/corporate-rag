English | [Русский](docs/ru/README.md)

# Corporate RAG

[![Backend CI](https://github.com/BraveTonni/corporate-rag/actions/workflows/backend-ci.yml/badge.svg)](https://github.com/BraveTonni/corporate-rag/actions/workflows/backend-ci.yml)
[![Frontend CI](https://github.com/BraveTonni/corporate-rag/actions/workflows/frontend.yml/badge.svg)](https://github.com/BraveTonni/corporate-rag/actions/workflows/frontend.yml)

A corporate RAG platform for a group of companies: a FastAPI backend, PostgreSQL,
SeaweedFS (S3), Qdrant, MinerU and DeepSeek, plus a Next.js frontend
("RAG Studio"). The entire stack comes up with **one command** from the repo
root. Documents are ingested via MinerU, chunked and indexed in PostgreSQL;
questions are answered strictly from the retrieved context with `[n]` citations
and an honest refusal when the knowledge base has no relevant material.
Retrieval is **hybrid**: lexical BM25 fused with Qdrant vector search
(Reciprocal Rank Fusion) and re-ranked (`none` / `heuristic` / `llm`) before
the context is assembled, with per-enterprise isolation at every stage. A
built-in batch evaluation module runs a question set against the system and
exports results for the jury.

## Quick start

Requirements:

- Docker Desktop (Windows/macOS) or Docker Engine with the **Compose v2.20+**
  plugin (Linux) — check with `docker compose version`;
- [`just`](https://github.com/casey/just) installed;
- internet and ~10 GB of free disk space for the first build. A GPU is not
  needed for the base stack: MinerU runs as a separate profile.
- Without Docker (development): Python 3.12+ and uv (backend), Node.js 22 and
  npm (frontend).

> The old `scripts/up.ps1` and `scripts/up.sh` entry points are **removed** and
> replaced by the justfile.

| Command | What it does |
| --- | --- |
| `just bootstrap` | create missing `.env` files from `.env.example` templates (never overwrites existing ones) |
| `just up` | bootstrap + `docker compose up -d --build` (full stack) |
| `just up-mineru` | same, with the MinerU GPU profile |
| `just down` | stop the stack |
| `just destroy` | `docker compose down -v` (deletes volumes) |
| `just ps` | `docker compose ps` |
| `just logs` | follow compose logs |
| `just health` | health checks of the running stack |
| `just backend-lint` | ruff check (backend) |
| `just backend-format` | ruff format (backend) |
| `just backend-typecheck` | pyright (backend) |
| `just backend-test` | pytest (uv + ruff + pyright + pytest toolchain) |
| `just frontend-install` | npm install (frontend) |
| `just frontend-lint` | eslint (frontend) |
| `just frontend-format` | prettier format (frontend) |
| `just frontend-typecheck` | tsc --noEmit (frontend) |
| `just frontend-build` | next build (frontend) |
| `just format` | format backend + frontend |
| `just check` | all quality gates (backend + frontend) |
| `just seed` | seed the contest corpus via `backend/scripts/seed_corpus.py` |

From the repo root:

```sh
just up
```

This creates missing `infra/.env`, `backend/.env`, `frontend/.env` from the
`.env.example` templates and starts the stack in the background. After startup
(the API waits for PostgreSQL and S3 readiness; the first build takes minutes):

| What | URL |
| --- | --- |
| Frontend (RAG Studio) | <http://localhost:3000> |
| API (FastAPI) | <http://localhost:8000> |
| Swagger UI | <http://localhost:8000/docs> |
| ReDoc | <http://localhost:8000/redoc> |
| Health (liveness) | <http://localhost:8000/health> |
| SeaweedFS S3 endpoint | <http://localhost:8333> (S3 API, no web UI) |
| Qdrant HTTP | <http://localhost:6333> |
| Qdrant gRPC | `localhost:6334` |
| MinerU (`mineru` profile only) | <http://localhost:8001/v1/health> |

For RAG answers via the API, put `LLM_API_KEY` into `backend/.env`
(`just bootstrap` creates the file from the template). Document parsing needs
MinerU: the local GPU profile (`just up-mineru`, NVIDIA GPU) or an external API
via `MINERU_API_URL` in `backend/.env`.

To load the contest corpus (58 documents) without a GPU, run `just seed` once
after startup — the script registers pre-computed MinerU results across the
"Миэлта", "СмартАгро" and "Агродинамика" enterprises via
`POST …/knowledge/documents/import-processed`.

Stop and reset:

```sh
just down      # stop containers (bind-mounted data stays)
just destroy   # stop and remove volumes (bind-mounted data still needs manual cleanup)
```

`docker compose down -v` does not delete bind-mounted data (`infra/*/data`,
`backend/knowledge`) — clean those manually and deliberately. Backup and
restore are described in
[docs/en/infrastructure/operations.md](docs/en/infrastructure/operations.md).

## What runs

| Service | Role | Host port | Compose profile |
| --- | --- | --- | --- |
| `web` | Next.js production build (RAG Studio, real API) | 3000 | always |
| `api` | FastAPI: documents, search, `/ask` | 8000 | always |
| `db` | PostgreSQL 17 | not published | always |
| `seaweedfs` | S3-compatible storage for sources and archives | 8333 | always |
| `qdrant` | vector DB used by the hybrid (semantic) retrieval stage | 6333, 6334 | always |
| `mineru` | MinerU 4.x + vLLM for PDF/DOCX parsing | 8001 | `mineru` (GPU required) |

Without a profile, `web`, `api`, `db`, `seaweedfs` and `qdrant` start. The
backend embeds chunks into Qdrant and queries it for nearest neighbours; if
Qdrant is unavailable, retrieval degrades to BM25-only. Modular compose files
and the `include` scheme are described in
[docs/en/infrastructure/compose.md](docs/en/infrastructure/compose.md).

## Architecture

| Layer | Technologies |
| --- | --- |
| Frontend | Next.js 16.5 (App Router), React 19.3, TypeScript 5.9, TailwindCSS 4.3, HeroUI 3.2, npm |
| Backend | FastAPI, Python 3.12+ (CI — 3.13), async SQLAlchemy 2, Pydantic v2, uv |
| Retrieval | hybrid BM25 + Qdrant vectors with RRF fusion, reranker (`none`/`heuristic`/`llm`) |
| Storage | PostgreSQL 17, SeaweedFS (S3), Qdrant |
| Document processing | MinerU 4.4.x (HTTP API, `mineru` profile, GPU) |
| LLM | DeepSeek (`https://api.deepseek.com/v1`, OpenAI-compatible) |
| Orchestration | Docker Compose: root `compose.yaml` assembles modules via `include` |

```mermaid
flowchart LR
    U["Browser / curl"] --> WEB["web :3000<br/>Next.js, RAG Studio"]
    U -->|Swagger, API| API["api :8000<br/>FastAPI"]
    WEB -->|REST + SSE| API
    API --> DB[("db<br/>PostgreSQL 17")]
    API --> S3[("seaweedfs<br/>S3 :8333")]
    API --> MU["mineru<br/>mineru profile, GPU"]
    API --> LLM["DeepSeek API"]
    QD[("qdrant<br/>reserved")] -.-> API
```

Detailed architecture and boundaries —
[docs/en/architecture.md](docs/en/architecture.md).

## Environment variables

Compose interpolates variables from three templates, which also serve as quick
start templates (`.env` files are not committed; `.gitignore` excludes them).
`just bootstrap` copies them automatically:

| File | What it configures |
| --- | --- |
| [`infra/.env.example`](infra/.env.example) | images, ports and bind addresses, PostgreSQL, S3, Qdrant, MinerU |
| [`backend/.env.example`](backend/.env.example) | API, CORS, DeepSeek (`LLM_*`), MinerU, RAG, S3 feature flag |
| [`frontend/.env.example`](frontend/.env.example) | frontend image, bind address and port, `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_API_MODE` |

Secrets (`LLM_API_KEY`, `POSTGRES_PASSWORD`, `S3_SECRET_KEY`, `QDRANT_API_KEY`)
live only in local `.env` files.

## Documentation

- English docs: [docs/en/README.md](docs/en/README.md) — documentation map and
  index
- Русская версия: [docs/ru/README.md](docs/ru/README.md)
- Runbooks: [docs/runbooks/README.md](docs/runbooks/README.md) — operational
  procedures
- Architecture: [docs/en/architecture.md](docs/en/architecture.md) /
  [docs/ru/architecture.md](docs/ru/architecture.md)
- [backend/README.md](backend/README.md) — API, layers, variables, tests
- [frontend/README.md](frontend/README.md) — screens, mock engine, code quality
- [infra/README.md](infra/README.md) — PostgreSQL, S3, Qdrant, MinerU
- [backend/AGENTS.md](backend/AGENTS.md) — backend development rules

UI screenshots:

![Chat — answer with citations and sources panel](docs/assets/chat.png)

![Knowledge base — documents, filters, indexing queue](docs/assets/sources.png)

## License

No `LICENSE` file is present in the repository yet — licensing is not finalized
at this point.
