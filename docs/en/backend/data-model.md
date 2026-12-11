English | [Русский](../../ru/backend/data-model.md)

# Data model

The backend stores knowledge in two PostgreSQL tables (locally — SQLite):
`knowledge_documents` and `knowledge_chunks`. There is no separate table for
enterprises, users or history. The models are described in
[`backend/app/models/knowledge.py`](../../../backend/app/models/knowledge.py);
table creation — in `app/db/init_db.py` via `Base.metadata.create_all`.

---

## 1. ER diagram

```mermaid
erDiagram
    KNOWLEDGE_DOCUMENTS ||--o{ KNOWLEDGE_CHUNKS : "contains"

    KNOWLEDGE_DOCUMENTS {
        int id PK
        string enterprise_id
        string title
        string source_filename
        string source_path
        string content_hash
        string status
        string processed_path
        string mineru_task_id
        int chunk_count
        text error_message
        datetime created_at
        datetime updated_at
    }

    KNOWLEDGE_CHUNKS {
        int id PK
        int document_id FK
        string enterprise_id
        int chunk_index
        int page
        string section
        text content
        datetime created_at
    }
```

Relationship: one document — many chunks. Deleting a document deletes its
chunks (`cascade="all, delete-orphan"` on the relationship and
`ON DELETE CASCADE` on the FK).

---

## 2. `knowledge_documents`

| Column | SQLAlchemy type | Nullable | Constraints / meaning |
| --- | --- | --- | --- |
| `id` | Integer, PK, autoincrement | no | internal id; in the API `1..2 147 483 647` |
| `enterprise_id` | String(64) | no | enterprise slug; indexed |
| `title` | String(500) | no | display name; from the `title` form field or the filename stem |
| `source_filename` | String(500) | no | original filename (sanitized basename) |
| `source_path` | String(1024) | no | path relative to `KNOWLEDGE_DIR`, e.g. `external/acme/<hash>_manual.pdf` |
| `content_hash` | String(64) | no | SHA-256 of the content |
| `status` | String(32) | no | `uploaded`, `processing`, `processed`, `failed`; default `uploaded`; indexed |
| `processed_path` | String(1024) | yes | path to the unpacked MinerU result relative to `KNOWLEDGE_DIR`, e.g. `processed/1/mineru` |
| `mineru_task_id` | String(256) | yes | reserved; **no code ever writes** this field |
| `chunk_count` | Integer | no | number of current chunks; default `0`; reset to `0` on `failed` |
| `error_message` | Text | yes | safe message of the last processing error |
| `created_at` | DateTime(timezone=True) | no | `server_default=now()` |
| `updated_at` | DateTime(timezone=True) | no | `server_default=now()`, `onupdate=now()` |

**Constraints and indexes:**

```text
UNIQUE (enterprise_id, content_hash)   -- deduplication within an enterprise
INDEX  (enterprise_id, status)         -- uploaded/processing queue
INDEX  (enterprise_id)                 -- filter by enterprise
INDEX  (status)                        -- utility index
```

Consequences:

- the same file for **different** enterprises is allowed;
- re-uploading the same content for the same enterprise — `409`;
- `content_hash` is not globally unique;
- `status` is a plain string, without CHECK/ENUM in the DB: values are set by
  the Python `StrEnum KnowledgeDocumentStatus`. Direct DB writes can break the
  invariant.

### 2.1 Statuses

```mermaid
stateDiagram-v2
    [*] --> uploaded: upload / sync
    uploaded --> processing: process / process-pending
    processing --> processed: MinerU + chunks
    processing --> failed: parsing / MinerU / FS error
    failed --> processing: re-process
    uploaded --> processing: re-process
    processed --> [*]: delete
    failed --> [*]: delete
```

| Status | Meaning |
| --- | --- |
| `uploaded` | file saved, not processed yet; picked up by `process-pending` |
| `processing` | a background task took the document |
| `processed` | MinerU finished, chunks written, `chunk_count > 0` |
| `failed` | processing failed; `error_message` filled, `chunk_count = 0` |

Transitions in code:

- `mark_processing` allows `uploaded` and `failed`; for `processing` and
  `processed` — `409`;
- `process-pending` selects only `uploaded`;
- the background processing `KnowledgeIngestionService.process_document` on a
  `processed` document returns it immediately (service-level idempotency);
- on error the transaction rolls back, the document is re-read and marked
  `failed` with a public message.

---

## 3. `knowledge_chunks`

| Column | SQLAlchemy type | Nullable | Constraints / meaning |
| --- | --- | --- | --- |
| `id` | Integer, PK, autoincrement | no | chunk id, used in `/search` (`chunk_id`) |
| `document_id` | Integer, FK → `knowledge_documents.id` | no | `ON DELETE CASCADE`; indexed |
| `enterprise_id` | String(64) | no | duplicated on the chunk for the SQL filter; indexed |
| `chunk_index` | Integer | no | ordinal number within the document, from `0` |
| `page` | Integer | yes | page number (1-based), if known |
| `section` | String(500) | yes | last heading at the time of the block |
| `content` | Text | no | chunk text |
| `created_at` | DateTime(timezone=True) | no | `server_default=now()` |

**Constraints and indexes:**

```text
UNIQUE (document_id, chunk_index)      -- chunk order is stable within a version
INDEX  (document_id)
INDEX  (enterprise_id)
INDEX  (enterprise_id, document_id)    -- retrieval fetch filter
```

Chunks are recreated on reprocessing: `replace_chunks` deletes all chunks of
the document and inserts new ones in one transaction. Therefore `chunk_id` may
change between reindexations, while `chunk_index` preserves the position.

---

## 4. `enterprise_id`: how isolation works

`enterprise_id` is a string, not a foreign key. There is no separate
`enterprises` table.

- Every document and **every** chunk carries `enterprise_id`.
- All repository queries filter by `enterprise_id`:
  - `get_document` — `id + enterprise_id`;
  - `list_documents` — `enterprise_id`;
  - `list_documents_by_status` — `enterprise_id + status`;
  - `list_chunks` — `enterprise_id` (+ optionally `document_id IN (...)`);
  - `count_chunks`, `get_document_by_hash`, `get_document_by_source` — too.
- `document_ids` in `/search` and `/ask` cannot bypass the filter: the query is
  still limited to `enterprise_id`.
- A foreign `document_id` in the path yields `404`, not `403` — the existence
  of the resource is not revealed.

**Limitation:** this is data isolation, not authorization. There is no
authentication, and `enterprise_id` is chosen by the client. Real permission
checks (who may read which enterprise) are not implemented.

**There is no group mode.** If a client passes `enterprise_id=group`, it is a
regular separate slug, not an aggregate of all enterprises. The frontend uses
`group` only in the mock engine.

---

## 5. Relation to file storage and S3

```text
KNOWLEDGE_DIR/
├── external/
│   ├── <enterprise-component>/<sha256>_<safe-name>   # upload via API
│   └── <file>                                        # legacy flat inbox for /sync
└── processed/
    └── <document_id>/mineru/...                      # unpacked MinerU ZIP
```

- `<enterprise-component>` — the sanitized `enterprise_id`; if the string
  changed during sanitization, a `-<sha256[:12]>` suffix is added for
  stability.
- `<safe-name>` — basename, allowed extensions, stem cut to 80 chars.
- `source_path` stores the path relative to `KNOWLEDGE_DIR`; the S3 key equals
  this path (`external/...`).
- S3 additionally stores `processed/<document_id>/mineru.zip`.

More on safe unpacking and parsing: [rag.md](rag.md).

---

## 6. Migrations and schema evolution

- `AUTO_CREATE_TABLES=true` (default) — `Base.metadata.create_all()` is called
  at startup.
- Alembic is **not connected**; there are no migrations;
  `infra/db/init/001_bootstrap.sql` contains only comments.
- `create_all` does not alter existing tables: schema evolution requires manual
  migrations or recreating the DB.

Before production: enable Alembic, disable `AUTO_CREATE_TABLES`, add migrations
and a rollback procedure.

---

## 7. Needs clarification

- `mineru_task_id` is declared in the model but never written — effectively a
  dead field (groundwork).
- The time format (`timezone=True`) depends on the DB; SQLite may return naive
  datetimes. In the API it is an ISO 8601 string, but the exact zone is not
  guaranteed.
- There is no CHECK constraint on `status`; the invariant is held only by code.
- There are no `size`, `kind`, `pages`, `normalized_score` fields that the
  frontend expects; see [../frontend/integration.md](../frontend/integration.md).

---

## Related documents

- [README.md](README.md)
- [api-contract.md](api-contract.md)
- [rag.md](rag.md)
- [configuration.md](configuration.md)
