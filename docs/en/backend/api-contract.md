English | [Русский](../../ru/backend/api-contract.md)

# API contract

The up-to-date specification is the live OpenAPI on the running service:
`/openapi.json`, `/docs`, `/redoc`. Below is the contract of the base endpoints.

The frontend integration added and uses:

- `GET /api/v1/enterprises` — the enterprise directory;
- `GET /api/v1/enterprises/{id}/knowledge/stats` — scope aggregates;
- `GET /api/v1/enterprises/{id}/knowledge/documents/{document_id}/chunks` — chunks;
- `POST /api/v1/enterprises/{id}/knowledge/documents/import-processed` — registration of ready MinerU results;
- `POST /api/v1/enterprises/{id}/knowledge/documents/{document_id}/reprocess` — reindexing;
- `POST /api/v1/enterprises/{id}/knowledge/ask/stream` — SSE `phase → sources → token → done`;
- `enterprise_id = group` — an aggregated read-only mode across all enterprises;
- `enterprise_id` in `/search` and `/ask` results — to avoid mixing companies in group mode;
- `/health` additionally returns `llm_configured`, `mineru_configured`, the upload limit and formats.

Text documents (`.md`, `.txt`, `.html`, `.htm`) are indexed without MinerU;
binary formats use MinerU or a previously saved
`knowledge/processed/<slug>/mineru` result.

The contract was generated from the actual `backend/app` code (branch `main`,
commit `648da1a`) and describes **only endpoints that really exist**. OpenAPI
is available on the running service: `/openapi.json`, Swagger UI — `/docs`,
ReDoc — `/redoc`.

---

## 1. General

| Parameter | Value |
| --- | --- |
| Base URL (local) | `http://localhost:8000` |
| API prefix | `/api/v1` (`API_V1_PREFIX`, changeable) |
| Format | JSON UTF-8; upload — `multipart/form-data` |
| Authentication | **none** |
| Versioning | path `/api/v1` |
| CORS | middleware, `allow_origins = CORS_ORIGINS` (default `http://localhost:3000`, `http://127.0.0.1:3000`, `http://localhost:5173`, `http://127.0.0.1:5173`), `allow_credentials=true`, methods and headers — `*` |

### 1.1 Path and parameters

Business endpoints are built from the enterprise:

```text
/api/v1/enterprises/{enterprise_id}/knowledge/...
```

| Parameter | Type | Rules | Example |
| --- | --- | --- | --- |
| `enterprise_id` | string in path | strip, 1–64 chars, regex `^[a-zA-Z0-9][a-zA-Z0-9_-]*$` | `acme`, `north`, `neft-south` |
| `document_id` | int in path | `1 ≤ id ≤ 2 147 483 647` | `42` |
| `offset` | query int | `0 ≤ offset ≤ 10 000 000`, default `0` | `0` |
| `limit` (list) | query int | `1 ≤ limit ≤ 100`, default `20` | `20` |
| `limit` (process-pending) | query int | `1 ≤ limit ≤ 20`, default `5` | `5` |
| `top_k` | JSON int | `1 ≤ top_k ≤ 30`, optional | `8` |
| `document_ids` | JSON array int | up to 50 items, each `1..2 147 483 647` | `[1, 2]` |

Invalid values yield the standard FastAPI `422`. `enterprise_id` validation goes
through `Annotated[str, StringConstraints(...)]`; `!bad` or an empty string
will not pass.

### 1.2 Error format

Domain errors (`AppError`) are returned uniformly:

```json
{
  "detail": "Knowledge document with id=9999 not found",
  "code": "not_found"
}
```

- `detail` — a safe human-readable message;
- `code` — a machine-readable code (`not_found`, `conflict`, ...);
- `422` — the standard FastAPI response (`detail` is an array of validation
  errors), without a `code` field;
- unexpected `500` exceptions are handled by FastAPI/Starlette in the standard
  way and have **no** guaranteed format — that is not a domain error.

### 1.3 Error codes

| HTTP | `code` | When it occurs |
| --- | --- | --- |
| `400` | `bad_request` | empty file; unsupported extension/filename; safe-save failure |
| `404` | `not_found` | the document does not exist for this enterprise (including someone else's `document_id`) |
| `409` | `conflict` | a document with the same SHA-256 already exists for the enterprise; the document is already `processing` or `processed` |
| `413` | `payload_too_large` | the uploaded file exceeds `KNOWLEDGE_MAX_UPLOAD_BYTES` |
| `422` | — | invalid `enterprise_id`, `id`, `offset`, `limit`, `title`, request body |
| `502` | `upstream_error` | S3 unavailable during upload; LLM returned an error/invalid response |
| `503` | `service_unavailable` | MinerU not configured; LLM not configured (but context exists) |
| `504` | `upstream_timeout` | LLM request timeout |

MinerU errors during background processing are **not** returned as an HTTP
response: the document is marked `failed`, and `error_message` contains a safe
message.

---

## 2. Utility endpoints

### 2.1 `GET /health`

Liveness check. Does **not** check the DB, S3, MinerU or LLM — only that the
application responds.

**Response `200`:**

```json
{
  "status": "ok",
  "app": "Hackathon API",
  "version": "0.1.0"
}
```

`app` and `version` come from `APP_NAME` and `APP_VERSION`.

```bash
curl http://localhost:8000/health
```

### 2.2 `GET /`

Brief service info; excluded from OpenAPI (`include_in_schema=False`).

**Response `200`:**

```json
{
  "app": "Hackathon API",
  "docs": "/docs",
  "health": "/health"
}
```

---

## 3. Documents

### 3.1 `POST /api/v1/enterprises/{enterprise_id}/knowledge/documents`

Upload a document. `multipart/form-data`:

| Field | Type | Required | Rules |
| --- | --- | --- | --- |
| `file` | file | yes | extension from `.pdf`, `.docx`, `.xlsx`, `.pptx`, `.html`, `.htm`, `.md`, `.txt`; size ≤ `KNOWLEDGE_MAX_UPLOAD_BYTES` (default 50 MiB) |
| `title` | string (form) | no | up to 500 chars; defaults to the filename without extension |

Behavior:

1. at most `KNOWLEDGE_MAX_UPLOAD_BYTES + 1` bytes are read; over the limit —
   `413`;
2. an empty file — `400`;
3. the content `SHA-256` is looked up for the enterprise; a duplicate — `409`;
4. the file is saved to `knowledge/external/<enterprise>/<sha256>_<safe-name>`;
5. when `S3_ENABLED=true` the original is mirrored to S3; an S3 error — `502`;
6. a `knowledge_documents` row is created with `status = "uploaded"`.

**Response `201`:**

```json
{
  "document": {
    "id": 1,
    "enterprise_id": "acme",
    "title": "Installation manual",
    "source_filename": "manual.pdf",
    "status": "uploaded",
    "chunk_count": 0,
    "error_message": null,
    "created_at": "2026-12-11T10:00:00Z",
    "updated_at": "2026-12-11T10:00:00Z"
  }
}
```

```bash
curl -X POST "http://localhost:8000/api/v1/enterprises/acme/knowledge/documents" \
  -F "file=@manual.pdf" \
  -F "title=Installation manual"
```

Windows PowerShell: use `curl.exe` (the `curl` alias may point to
`Invoke-WebRequest`).

### 3.2 `GET /api/v1/enterprises/{enterprise_id}/knowledge/documents`

List of the enterprise's documents, newest first (`ORDER BY id DESC`).

Query: `offset` (default `0`), `limit` (default `20`, max `100`).

**Response `200`:**

```json
{
  "items": [
    {
      "id": 2,
      "enterprise_id": "acme",
      "title": "SLA 2025",
      "source_filename": "SLA 2025.docx",
      "status": "processed",
      "chunk_count": 14,
      "error_message": null,
      "created_at": "2026-12-11T10:05:00Z",
      "updated_at": "2026-12-11T10:06:00Z"
    }
  ],
  "total": 1,
  "offset": 0,
  "limit": 20
}
```

```bash
curl "http://localhost:8000/api/v1/enterprises/acme/knowledge/documents?offset=0&limit=20"
```

### 3.3 `POST /api/v1/enterprises/{enterprise_id}/knowledge/documents/sync`

Register files already lying in the **root** of `knowledge/external/` (legacy
flat inbox). Files in enterprise subdirectories are not scanned — they were
already registered at upload via the API. SHA-256 duplicates are skipped. File
read errors and insert conflicts increase `skipped`. S3 mirroring errors are
only logged.

**Response `200`:**

```json
{
  "created": [
    {
      "id": 3,
      "enterprise_id": "acme",
      "title": "notes",
      "source_filename": "notes.txt",
      "status": "uploaded",
      "chunk_count": 0,
      "error_message": null,
      "created_at": "2026-12-11T10:10:00Z",
      "updated_at": "2026-12-11T10:10:00Z"
    }
  ],
  "skipped": 0
}
```

```bash
curl -X POST "http://localhost:8000/api/v1/enterprises/acme/knowledge/documents/sync"
```

### 3.4 `POST /api/v1/enterprises/{enterprise_id}/knowledge/documents/process-pending`

Queue a batch of documents with `status = "uploaded"` for processing.

Query: `limit` (default `5`, from `1` to `20`). If `MINERU_API_URL` is not set
— `503`. For each document `mark_processing` is called; conflicts (the document
is already `processing`/`processed`) are silently skipped. A background task is
added for every scheduled document.

**Response `202`:**

```json
{
  "scheduled": [
    {
      "id": 3,
      "enterprise_id": "acme",
      "title": "notes",
      "source_filename": "notes.txt",
      "status": "processing",
      "chunk_count": 0,
      "error_message": null,
      "created_at": "2026-12-11T10:10:00Z",
      "updated_at": "2026-12-11T10:10:05Z"
    }
  ]
}
```

If there is nothing to process — `202` with `{"scheduled": []}`.

```bash
curl -X POST "http://localhost:8000/api/v1/enterprises/acme/knowledge/documents/process-pending?limit=5"
```

### 3.5 `GET /api/v1/enterprises/{enterprise_id}/knowledge/documents/{document_id}`

One document of the enterprise. A foreign id or a non-existent one — `404`.

**Response `200`:** a `KnowledgeDocumentRead` object (see §3.1).

```bash
curl "http://localhost:8000/api/v1/enterprises/acme/knowledge/documents/1"
```

### 3.6 `DELETE /api/v1/enterprises/{enterprise_id}/knowledge/documents/{document_id}`

Delete a document. Chunks are deleted (FK `ON DELETE CASCADE`), the local
`knowledge/processed/<id>/`; when `S3_ENABLED=true` the prefix
`processed/<id>/` is deleted best-effort. S3/FS errors during deletion are only
logged.

**Response `204`** with no body. Non-existent/foreign — `404`.

```bash
curl -X DELETE "http://localhost:8000/api/v1/enterprises/acme/knowledge/documents/1"
```

### 3.7 `POST /api/v1/enterprises/{enterprise_id}/knowledge/documents/{document_id}/process`

Start processing a single document in the background.

- `MINERU_API_URL` not set — `503`;
- document not found/foreign — `404`;
- already `processing` or `processed` — `409`;
- otherwise the status becomes `processing`, a `BackgroundTasks` task is added,
  and the response is `202` with the updated document.

**Response `202`:** a `KnowledgeDocumentRead` object with
`status = "processing"`.

```bash
curl -X POST "http://localhost:8000/api/v1/enterprises/acme/knowledge/documents/1/process"
```

> Processing runs in the API process. If the process restarts during
> processing, the document may remain in `processing`; there is no automatic
> recovery.

---

## 4. Search

### 4.1 `POST /api/v1/enterprises/{enterprise_id}/knowledge/search`

Lexical BM25 search over the chunks of one enterprise.

Body:

```json
{
  "query": "fuel level sensor installation",
  "top_k": 8,
  "document_ids": [1, 2]
}
```

| Field | Type | Required | Rules |
| --- | --- | --- | --- |
| `query` | string | yes | 1–2000 chars; strip; empty after strip → empty result |
| `top_k` | int or `null` | no | 1–30; default `RAG_TOP_K` (8) |
| `document_ids` | array or `null` | no | up to 50 ids; restricts the search to the enterprise's documents |

Algorithm: load the enterprise's chunks (optionally only the selected
documents), build BM25 in memory, filter `score < RAG_MIN_SCORE`, cap
`RAG_MAX_CHUNKS_PER_DOCUMENT` chunks per document, take `top_k`.

**Response `200`:**

```json
{
  "enterprise_id": "acme",
  "query": "fuel level sensor installation",
  "total": 2,
  "documents_used": 2,
  "results": [
    {
      "document_id": 1,
      "document_title": "Installation manual",
      "chunk_id": 17,
      "chunk_index": 3,
      "page": 12,
      "section": "Sensor connection",
      "score": 7.423115,
      "content": "Connect the sensor to the connector..."
    },
    {
      "document_id": 2,
      "document_title": "Maintenance regulations",
      "chunk_id": 41,
      "chunk_index": 0,
      "page": 1,
      "section": "Power check",
      "score": 2.104887,
      "content": "Before checking the power supply make sure..."
    }
  ]
}
```

`score` is **raw BM25**, not normalized to 0..1 and not comparable across
different queries. `total` equals the length of `results`; `documents_used` is
the number of unique documents in the results.

```bash
curl -X POST "http://localhost:8000/api/v1/enterprises/acme/knowledge/search" \
  -H "Content-Type: application/json" \
  -d '{"query":"fuel level sensor installation","top_k":8}'
```

---

## 5. Grounded answer

### 5.1 `POST /api/v1/enterprises/{enterprise_id}/knowledge/ask`

Answer a question strictly from the found chunks.

Body:

```json
{
  "question": "How do I connect the sensor and check the power?",
  "top_k": 8,
  "document_ids": [1, 2]
}
```

| Field | Type | Required | Rules |
| --- | --- | --- | --- |
| `question` | string | yes | 1–4000 chars |
| `top_k` | int or `null` | no | 1–30; default `RAG_TOP_K` |
| `document_ids` | array or `null` | no | up to 50 ids |

Behavior:

1. The same retrieval as in `/search` runs.
2. **If there are no chunks** — `200`, `insufficient: true`, the refusal text,
   `sources: []`, the LLM is **not called**.
3. If chunks exist but `LLM_BASE_URL`/`LLM_MODEL` are not configured — `503`.
4. Context is assembled from the chunks: max 12 000 chars, each chunk is cut to
   2 000 chars, header `[n] Document: ...; page: ...; section: ...`.
5. A DeepSeek call (OpenAI-compatible `/chat/completions`). Timeout — `504`,
   provider error — `502`, missing configuration — `503`.
6. If the LLM answer contains `НЕДОСТАТОЧНО_ИНФОРМАЦИИ` or
   `INSUFFICIENT_INFORMATION` — `insufficient: true`, `sources: []`.
7. Otherwise — the answer as is, `insufficient: false`, `sources` — the chunks
   included in the context.

**Response `200` (success):**

```json
{
  "enterprise_id": "acme",
  "question": "How do I connect the sensor and check the power?",
  "answer": "The sensor connects to the connector, then the power is checked [1][2].",
  "insufficient": false,
  "model": "deepseek-chat",
  "documents_used": 2,
  "retrieved_chunks": 4,
  "sources": [
    {
      "document_id": 1,
      "document_title": "Installation manual",
      "chunk_index": 3,
      "page": 12,
      "score": 7.423115,
      "excerpt": "Connect the sensor to the connector..."
    }
  ]
}
```

**Response `200` (no context, LLM not called):**

```json
{
  "enterprise_id": "acme",
  "question": "What is the weather tomorrow?",
  "answer": "The knowledge base does not contain information sufficient to answer this question. Rephrase or add the relevant documents.",
  "insufficient": true,
  "model": null,
  "documents_used": 0,
  "retrieved_chunks": 0,
  "sources": []
}
```

**Response `200` (LLM considers the context insufficient):**

```json
{
  "enterprise_id": "acme",
  "question": "How much does the equipment cost?",
  "answer": "The found documents do not contain enough information for a reliable answer. Refine the question or refer to other documents in the knowledge base.",
  "insufficient": true,
  "model": "deepseek-chat",
  "documents_used": 1,
  "retrieved_chunks": 1,
  "sources": []
}
```

```bash
curl -X POST "http://localhost:8000/api/v1/enterprises/acme/knowledge/ask" \
  -H "Content-Type: application/json" \
  -d '{"question":"How do I connect the sensor and check the power?","top_k":8}'
```

> Citations `[n]` are produced by the LLM. The backend does not parse or
> validate the markers in `answer`; `sources` are the chunks passed into the
> context, in `[1], [2], ...` order. Numbering in the answer text may not match
> the `sources` indexes if the model errs — a known limitation.

---

## 6. Response code summary

| Code | Where used |
| --- | --- |
| `200` | `GET /health`, `GET /`, document list/get, `sync`, `search`, `ask` |
| `201` | `POST /documents` |
| `202` | `POST /documents/process-pending`, `POST /documents/{id}/process` |
| `204` | `DELETE /documents/{id}` |
| `400` | empty file, unsupported extension/name |
| `404` | document not found for the enterprise |
| `409` | content duplicate, document already processing/processed |
| `413` | upload size exceeded |
| `422` | path/query/body/form validation error |
| `502` | S3 unavailable at upload; LLM returned an error |
| `503` | MinerU/LLM not configured |
| `504` | LLM timeout |

---

## 7. Security and boundaries

- **No authentication.** `Authorization` headers/cookies are not checked.
  `enterprise_id` is just a path parameter; any client can use any slug.
- **Enterprise isolation** is implemented at the data level: all
  document/chunk queries are filtered by `enterprise_id` in SQL. Therefore via
  `document_ids` or an id in the path one cannot get another enterprise's
  chunks, **if** only the id is known. But this is not a replacement for
  authorization.
- **Upload is limited** by `KNOWLEDGE_MAX_UPLOAD_BYTES` and the extension list;
  names are sanitized, MinerU archives are unpacked with protection against
  path traversal and symlinks.
- **Secrets** (LLM/S3/MinerU keys) are read only from the environment and are
  never returned in responses; provider error bodies are not logged.
- **CORS** by default allows the frontend on `localhost:3000` and the dev port
  `5173`.
- **Rate limiting, request id, idempotency** are absent.

---

## 8. Needs clarification

- The `created_at`/`updated_at` format depends on the DB (SQLite/PostgreSQL)
  and Pydantic serialization; the examples show ISO 8601.
- `model` in `/ask` is `LLM_MODEL`; on a refusal without an LLM call it is
  `null`.
- `documents_used` in an LLM `insufficient` answer is counted over the chunks
  included in the context and is not automatically zero.
- The contract does not describe `500`; on an unexpected error the response
  format is determined by FastAPI and is not guaranteed.
- There are no endpoints for history, settings, feedback, SSE, the enterprise
  list and document chunks; the frontend expects them in its project contract
  (see [../frontend/integration.md](../frontend/integration.md)).

---

## Related documents

- [README.md](README.md)
- [data-model.md](data-model.md)
- [rag.md](rag.md)
- [configuration.md](configuration.md)
- [testing.md](testing.md)
