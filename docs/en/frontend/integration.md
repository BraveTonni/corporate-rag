English | [Русский](../../ru/frontend/integration.md)

# Frontend ↔ backend integration

Status: **connected**. The frontend works with the real API
(`NEXT_PUBLIC_API_MODE=auto|backend`); the mock engine remains a fallback when
the backend is unavailable. The client —
[`frontend/lib/backend.ts`](../../../frontend/lib/backend.ts), mapping —
[`frontend/lib/sdk/mapping.ts`](../../../frontend/lib/sdk/mapping.ts), facade —
[`frontend/lib/api.ts`](../../../frontend/lib/api.ts).

Implemented: the enterprise list, group mode (server-side aggregation),
documents, upload/processing/reindexing/deletion, document chunks, search,
`/ask` and the SSE `/ask/stream` (`phase → sources → token → done`), fallback
to a search-only answer when the LLM is unavailable.

Below, the original project-level contract review and decision history is
preserved; the "gaps" and "plan" sections describe the state before the
connection.

The source of truth for the API is the backend code; the frontend's design
expectations from
[`frontend/notes/06-backend-contract.md`](../../../frontend/notes/06-backend-contract.md)
remain a reference, but the actual API differs.

---

## 1. What already exists

| Layer | State |
| --- | --- |
| Backend HTTP API | ✅ implemented: `/api/v1/enterprises/{enterprise_id}/knowledge/...` |
| Backend document processing | ✅ MinerU + chunks + BM25 |
| Backend grounded answer | ✅ DeepSeek, `insufficient` |
| Frontend UI | ✅ 4 screens, state, mock search and stream |
| Frontend network client | ⛔ absent |
| mock/backend switcher | ⛔ absent |
| `NEXT_PUBLIC_API_URL` | ⛔ unused in code (notes only) |

The actual backend contract in brief:

```text
GET  /health
GET  /
POST /api/v1/enterprises/{enterprise_id}/knowledge/documents
GET  /api/v1/enterprises/{enterprise_id}/knowledge/documents?offset=&limit=
GET  /api/v1/enterprises/{enterprise_id}/knowledge/documents/{id}
DELETE /api/v1/enterprises/{enterprise_id}/knowledge/documents/{id}
POST /api/v1/enterprises/{enterprise_id}/knowledge/documents/sync
POST /api/v1/enterprises/{enterprise_id}/knowledge/documents/process-pending?limit=
POST /api/v1/enterprises/{enterprise_id}/knowledge/documents/{id}/process
POST /api/v1/enterprises/{enterprise_id}/knowledge/search
POST /api/v1/enterprises/{enterprise_id}/knowledge/ask
```

Full schemas — [../backend/api-contract.md](../backend/api-contract.md).

---

## 2. Model mapping

### 2.1 Documents

| Frontend (`lib/types.ts`) | Backend | Rule |
| --- | --- | --- |
| `id: string` | `id: number` | synthesize `be:{enterprise_id}:{id}`, reverse splitting — in the adapter |
| `enterpriseId` | `enterprise_id` | as is; enterprise slugs — from the config/directory |
| `name` | `title` or `source_filename` | `title` has priority |
| `kind` | — | from the `source_filename` extension; unknown → `txt` |
| `size` | — | `0` (the field is not in the API) |
| `pages` | — | `max(page)` over chunks or `chunk_count` while there are no chunks |
| `status` | `uploaded/processing/processed/failed` | `uploaded → queued`, `processing → processing`, `processed → ready`, `failed → failed` |
| `progress`, `stage` | — | computed on the client from status/polling |
| `chunks` | — | `[]` until a chunks endpoint appears |
| `error` | `error_message` | as is (already a safe message) |
| `addedAt` | `created_at` | ISO 8601 |
| — | `chunk_count` | use for `pages`/counters |

### 2.2 Search and answer

| Frontend (`Cite`) | Backend (`/search` / `/ask`) | Rule |
| --- | --- | --- |
| `n` | order of `sources[]` | `1..n`, matches `[n]` in the prompt |
| `chunkId` | `chunk_id` (search) / `chunk_index` (ask) | for ask synthesize `be:{doc_id}:{chunk_index}`; `chunk_id` is absent in ask |
| `docId` | `document_id` | `be:{enterprise}:{document_id}` |
| `enterpriseId` | — | search/ask responses have **no** `enterprise_id` on a source; take it from the request/document |
| `title` | `document_title` | as is |
| `page` | `page` | `?? 1` |
| `snippet` | `excerpt` (ask) / `content` (search) | as is; the ask excerpt is ≤ 400 chars |
| `score` | `score` | **raw BM25**; normalize: `score / max(scores)` for a 0..1 display |

| Frontend (`Answer`) | Backend (`/ask`) | Rule |
| --- | --- | --- |
| `text` | `answer` | as is |
| `cites` | `sources` | mapping above |
| `abstained` | `insufficient` | direct mapping |
| `reason` | — | infer from `insufficient` and the presence of `sources`; there is no exact reason |
| `maxScore` | — | compute on the client from `sources[].score` |
| `Message.meta.model` | `model` | as is |
| `Message.meta.tokens` | — | none; can be counted locally |
| `Message.meta.latency` | — | measure on the client |
| — | `documents_used`, `retrieved_chunks` | show "sources: N" |

### 2.3 Statuses

```text
backend uploaded   → frontend queued
backend processing → frontend processing
backend processed  → frontend ready
backend failed     → frontend failed
frontend stale     → not returned by the backend (used only by the mock)
```

`progress` and `stage` are not returned by the backend: they must be computed
from the status, and `stage` labels must be rendered on the client.

---

## 3. Gaps (what does not match)

| Frontend expectation | Backend fact | Status | Impact |
| --- | --- | --- | --- |
| Group of companies as a scope | only `enterprise_id`; no aggregate | ⛔ | group mode does not work without backend changes |
| SSE token streaming | `/ask` returns the finished JSON | ⛔ | need `ask/stream` or client-side typing simulation |
| `GET /api/v1/enterprises` | no endpoint | ⛔ | nothing to fill `ScopePicker` with |
| `GET /documents/{id}/chunks` | no endpoint | ⛔ | the document page will not show chunks |
| `score` 0..1 | raw BM25 | ⛔ | normalize on the client or add `score_max` |
| `kind`, `size`, `pages` | only `source_filename`, `chunk_count` | 🟡 | derive from the extension/chunks |
| `title`/`source_filename` | present | ✅ | — |
| `error_message` | present | ✅ | — |
| History, settings, feedback | no endpoints | ⛔ | stay in `localStorage` |
| Upload + process | present | ✅ | can be connected |
| CORS for `localhost:3000` | default/example already includes `3000` | ✅ | can be connected |
| Citation normalization/validation | the backend does not validate `[n]` | 🟡 | the UI must not claim the marker is verified |

---

## 4. Integration plan

```mermaid
sequenceDiagram
    autonumber
    participant UI as React UI
    participant A as lib/api.ts (adapter)
    participant B as Backend FastAPI

    UI->>A: query(docs, question, settings)
    A->>B: POST /api/v1/enterprises/{id}/knowledge/ask
    B-->>A: {answer, insufficient, sources, ...}
    A->>A: toCite()/toAnswer(), normalize score
    A-->>UI: Answer
    UI->>UI: local simulation of phases/typing
```

### Stage A — adapter without backend changes

1. Add `lib/backend.ts` — a typed client:
   `health`, `listDocuments`, `uploadDocument`, `processDocument`,
   `deleteDocument`, `syncDocuments`, `search`, `ask`.
2. Base URL — `NEXT_PUBLIC_API_URL` (default `http://localhost:8000`);
   prefix `/api/v1`; `enterprise_id` — in the path.
3. Mappers `toDoc`, `toCite`, `toAnswer` per §2; normalize scores and statuses.
4. In `lib/api.ts` add the switcher `NEXT_PUBLIC_API_MODE=mock|backend`,
   preserving signatures (`read`, `index`, `query`, `stream`, `draft`,
   `failed`).
5. Upload: `POST /documents` → `POST /documents/{id}/process` → polling
   `GET /documents` every ~2 s until `processed/failed`.
6. Chat: `POST /ask`; while there is no answer show the phases from
   `stages.ts`, then progressively render the finished text. On
   `insufficient` — the existing refusal; sources are empty.
7. Keep history, settings and feedback in `localStorage`; from settings pass
   only `top_k` (and `document_ids`, if they appear) to the backend.
8. Errors: `502/503/504` → `error` state with Retry; `413` → a size message;
   `409` → "the document is already uploaded"; `422` → highlight the field.

### Stage B — backend changes

1. `GET /api/v1/enterprises` — the enterprise directory for `ScopePicker`.
2. Group mode: `enterprise_id=group` with server-side merging, or a separate
   endpoint; add `enterprise_id` to `sources`.
3. SSE `POST .../knowledge/ask/stream` with events
   `phase → sources → token → done`.
4. `GET .../documents/{id}/chunks` with `chunk_index`, `page`, `section`,
   `content` — for the document page and deep links.
5. `score_max` or a normalized `score`; optionally `size`, `kind`, `pages` on
   the document.
6. Add `http://localhost:3000` to `CORS_ORIGINS` (and/or document a proxy).

### Stage C — verification

- run the demo scenario on real documents;
- check enterprise isolation (a foreign enterprise's document → `404`);
- check the refusal without context (the LLM is not called);
- check `insufficient` from the LLM;
- check CORS from the browser;
- remove seed documents from the working mode (keep them only for the mock).

---

## 5. Limitations and risks

1. **Relevance threshold.** The UI uses a `threshold` of 0..1; the backend
   filters by the raw `RAG_MIN_SCORE=0.01` and does not accept a threshold from
   the request. Moving the threshold to the backend or normalizing the score is
   a separate decision.
2. **Chunk size.** The frontend settings (default 512/64) do not affect the
   backend (1200/200); chunking parameters are set only by backend env.
3. **Identifiers.** `chunk_id` changes on reindexing; the `?chunk=` deep link
   must open the document correctly even if the chunk is gone.
4. **Citations.** The backend does not verify that `[n]` in the answer
   corresponds to `sources`; the UI must not present this as a guarantee.
5. **Security.** There is no authentication; `enterprise_id` can be anything.
   The current scheme must not be treated as data protection under public
   access.
6. **Network.** The frontend makes no requests yet, so CORS/errors/timeouts
   have not been tested live.

---

## 6. Manual API check

```powershell
curl.exe http://localhost:8000/health
curl.exe "http://localhost:8000/api/v1/enterprises/acme/knowledge/documents?limit=5"
curl.exe -X POST "http://localhost:8000/api/v1/enterprises/acme/knowledge/search" `
  -H "Content-Type: application/json" `
  -d '{\"query\":\"sensor installation\",\"top_k\":5}'
curl.exe -X POST "http://localhost:8000/api/v1/enterprises/acme/knowledge/ask" `
  -H "Content-Type: application/json" `
  -d '{\"question\":\"How do I connect the sensor?\"}'
```

CORS is checked from the browser at `http://localhost:3000`; on a preflight
error fix `CORS_ORIGINS` on the backend — the frontend code does not change.

---

## 7. Needs clarification

- Which `enterprise_id` values correspond to real enterprises and how do they
  map to the demo corpus (`group`, `north`, `south`, `logistics`, `service`)?
- Is a group mode needed on the backend, or will the frontend fan out requests
  per enterprise?
- Will there be SSE `/ask/stream`, or is client-side typing simulation
  acceptable for the demo?
- Will `GET /documents/{id}/chunks` and the `size`/`kind`/`pages` fields
  appear?
- What `CORS_ORIGINS` will the shared environment use?
- Is authentication needed before the frontend connects to real data?

---

## Related documents

- [README.md](README.md)
- [../backend/api-contract.md](../backend/api-contract.md)
- [../backend/rag.md](../backend/rag.md)
- [`frontend/notes/12-backend-integration.md`](../../../frontend/notes/12-backend-integration.md)
