English | [Русский](../ru/README.md)

# Corporate RAG documentation

Docs-as-code: Markdown only, in git, with cross-links and Mermaid diagrams —
no binary artifacts or external wikis. The source of truth is the code in this
repository; when they disagree, the documentation is considered outdated and is
fixed together with the code.

**What is described:** a corporate RAG system for the «Нефрит» group of
companies: FastAPI backend, PostgreSQL, SeaweedFS S3, Qdrant, MinerU and
DeepSeek, plus a Next.js frontend, Docker Compose infrastructure and CI/CD.

**State of the code the documentation was verified against:** branch `main`,
commit `648da1a` (`chore(backend): add pytest-cov for coverage gates`). The
documentation was merged into `main` in merge commit `c586550`; at creation
time it was verified against commit `f356d73`, after which only the `pytest-cov`
dev dependency was added to `main`.

---

## Status legend

| Status | Meaning |
| --- | --- |
| ✅ implemented | present in the code and covered by tests or explicitly verifiable behavior |
| 🟡 partial | present in the code, but with limitations; the limitations are described in text |
| ⛔ not implemented | absent from the code; may be groundwork or a plan |
| 🧪 infrastructure | the service is up, but the application does not use it |

Statuses are assigned based on the actual code, not the README or notes. Where
README/notes disagree with the code, it is explicitly flagged in the
"Needs clarification" section of the corresponding document.

---

## Documentation map

### General

| Document | About |
| --- | --- |
| [architecture.md](architecture.md) | overall architecture: frontend → API → services → PostgreSQL / S3 / MinerU / LLM; data flows; boundaries and statuses |
| [ci-cd.md](ci-cd.md) | GitHub Actions, Trivy, Dependabot, branches `main` / `backend` / `docs`, what runs and when |
| [operations/mineru-processing.md](operations/mineru-processing.md) | MinerU batch-processing status and handoff notes |

### Backend

| Document | About |
| --- | --- |
| [backend/README.md](backend/README.md) | backend overview, layers, directory structure, quick start |
| [backend/api-contract.md](backend/api-contract.md) | all real HTTP endpoints, request/response schemas, error codes, curl examples |
| [backend/data-model.md](backend/data-model.md) | `knowledge_documents`, `knowledge_chunks`, `enterprise_id`, lifecycle, indexes |
| [backend/rag.md](backend/rag.md) | ingestion, MinerU, parsing, chunking, BM25, DeepSeek, citations, `insufficient` refusal |
| [backend/configuration.md](backend/configuration.md) | environment variables, defaults, validation, secrets |
| [backend/testing.md](backend/testing.md) | test layers, AAA, pytest / pyright / ruff, coverage, what is not covered |

### Frontend

| Document | About |
| --- | --- |
| [frontend/README.md](frontend/README.md) | screens, state, mock engine, stack, running, limitations |
| [frontend/integration.md](frontend/integration.md) | actual backend contract, field mapping, gaps, integration plan |

### Infrastructure

| Document | About |
| --- | --- |
| [infrastructure/compose.md](infrastructure/compose.md) | root and modular compose files, env files, profiles, ports |
| [infrastructure/services.md](infrastructure/services.md) | PostgreSQL, SeaweedFS, Qdrant, MinerU: purpose, volumes, healthchecks |
| [infrastructure/operations.md](infrastructure/operations.md) | running, health checks, backup/reset, troubleshooting |

Operational runbooks (step-by-step procedures) live in
[docs/runbooks/](../runbooks/README.md).

---

## Where to start

- **I want to bring up the stack:** [../../README.md](../../README.md#quick-start) → [infrastructure/operations.md](infrastructure/operations.md) → [infrastructure/compose.md](infrastructure/compose.md).
- **I want to call the API:** [backend/api-contract.md](backend/api-contract.md) → [backend/configuration.md](backend/configuration.md).
- **I want to understand how RAG works:** [backend/rag.md](backend/rag.md) → [backend/data-model.md](backend/data-model.md).
- **I am connecting the frontend to the backend:** [frontend/integration.md](frontend/integration.md).
- **I want to see how the project is structured as a whole:** [architecture.md](architecture.md).

---

## Boundaries and important caveats

1. **There is no authentication or authorization.** `enterprise_id` is a path
   parameter, not a verified principal. Enterprise isolation is implemented as
   a filter in SQL, but any client may pass any `enterprise_id`. More:
   [backend/api-contract.md](backend/api-contract.md).
2. **There is no group mode on the backend.** The `group` value in the frontend
   is a client-side convention of the mock engine. The backend does not
   aggregate documents of several enterprises. More:
   [frontend/integration.md](frontend/integration.md).
3. **Frontend is not yet connected to the backend.** `frontend/lib/api.ts` is a
   facade over the mock engine; there are no network requests (`fetch`,
   `EventSource`) in the frontend code. More:
   [frontend/README.md](frontend/README.md).
4. **Qdrant is not used by the application.** The service is started in
   `infra/`, but the backend makes no requests to it; search is in-memory
   lexical BM25. More: [infrastructure/services.md](infrastructure/services.md).
5. **CI configuration is described from the workflow files.** The actual result
   of the latest GitHub Actions runs is not confirmed in this documentation,
   and no claim is made that CI is green. More: [ci-cd.md](ci-cd.md).
6. **No secrets in the documentation.** Only variable names and their
   requirements. Real values live in local `.env` files and are not committed.

---

## How to maintain docs-as-code

- The `docs/` directory is the only home of documentation; when the API, DB
  schema, environment variables or compose change, update the corresponding
  file in the same pull request.
- Links are relative, file to file; anchors are in `kebab-case`.
- Mermaid diagrams must stay valid: do not use HTML or complex characters
  inside node labels without quotes.
- Do not paste generated artifacts, screenshots or secrets.
- Check links before committing (for example, with a script that reads Markdown
  links and verifies that the files exist).
