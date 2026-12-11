[English](../../en/backend/api-contract.md) | Русский

# API-контракт

Актуальная спецификация — живой OpenAPI на работающем сервисе:
`/openapi.json`, `/docs`, `/redoc`. Ниже — контракт базовых эндпоинтов.

Интеграция с фронтендом добавила и использует:

- `GET /api/v1/enterprises` — справочник предприятий;
- `GET /api/v1/enterprises/{id}/knowledge/stats` — агрегаты области;
- `GET /api/v1/enterprises/{id}/knowledge/documents/{document_id}/chunks` — фрагменты;
- `POST /api/v1/enterprises/{id}/knowledge/documents/import-processed` — регистрация готовых MinerU-результатов;
- `POST /api/v1/enterprises/{id}/knowledge/documents/{document_id}/reprocess` — переиндексация;
- `POST /api/v1/enterprises/{id}/knowledge/ask/stream` — SSE `phase → sources → token → done`;
- `enterprise_id = group` — агрегированный read-only режим по всем предприятиям;
- `enterprise_id` в результатах `/search` и `/ask` — чтобы не смешивать компании в групповом режиме;
- `/health` дополнительно отдаёт `llm_configured`, `mineru_configured`, лимит и форматы загрузки.

Текстовые документы (`.md`, `.txt`, `.html`, `.htm`) индексируются без MinerU;
для бинарных форматов используется MinerU или ранее сохранённый результат
`knowledge/processed/<slug>/mineru`.

Контракт сгенерирован по фактическому коду `backend/app` (ветка `main`, коммит
`648da1a`) и описывает **только реально существующие** эндпоинты. OpenAPI
доступен на работающем сервисе: `/openapi.json`, Swagger UI — `/docs`, ReDoc —
`/redoc`.

---

## 1. Общие сведения

| Параметр | Значение |
| --- | --- |
| Base URL (локально) | `http://localhost:8000` |
| Префикс API | `/api/v1` (`API_V1_PREFIX`, можно изменить) |
| Формат | JSON UTF-8; загрузка — `multipart/form-data` |
| Аутентификация | **нет** |
| Версионирование | путь `/api/v1` |
| CORS | middleware, `allow_origins = CORS_ORIGINS` (по умолчанию `http://localhost:3000`, `http://127.0.0.1:3000`, `http://localhost:5173`, `http://127.0.0.1:5173`), `allow_credentials=true`, методы и заголовки — `*` |

### 1.1 Путь и параметры

Бизнес-эндпоинты строятся от предприятия:

```text
/api/v1/enterprises/{enterprise_id}/knowledge/...
```

| Параметр | Тип | Правила | Пример |
| --- | --- | --- | --- |
| `enterprise_id` | string в пути | strip, 1–64 символа, regex `^[a-zA-Z0-9][a-zA-Z0-9_-]*$` | `acme`, `north`, `neft-south` |
| `document_id` | int в пути | `1 ≤ id ≤ 2 147 483 647` | `42` |
| `offset` | query int | `0 ≤ offset ≤ 10 000 000`, по умолчанию `0` | `0` |
| `limit` (список) | query int | `1 ≤ limit ≤ 100`, по умолчанию `20` | `20` |
| `limit` (process-pending) | query int | `1 ≤ limit ≤ 20`, по умолчанию `5` | `5` |
| `top_k` | JSON int | `1 ≤ top_k ≤ 30`, опционально | `8` |
| `document_ids` | JSON array int | до 50 элементов, каждый `1..2 147 483 647` | `[1, 2]` |

Невалидные значения дают стандартный `422` FastAPI. Валидация `enterprise_id`
идёт через `Annotated[str, StringConstraints(...)]`; `!bad` или пустая строка
не пройдут.

### 1.2 Формат ошибок

Доменные ошибки (`AppError`) возвращаются единообразно:

```json
{
  "detail": "Knowledge document with id=9999 not found",
  "code": "not_found"
}
```

- `detail` — безопасное человекочитаемое сообщение;
- `code` — машиночитаемый код (`not_found`, `conflict`, ...);
- `422` — стандартный ответ FastAPI (`detail` — массив ошибок валидации), без
  поля `code`;
- непредвиденные исключения `500` обрабатываются FastAPI/Starlette стандартно и
  **не** имеют гарантированного формата — это не доменная ошибка.

### 1.3 Коды ошибок

| HTTP | `code` | Когда возникает |
| --- | --- | --- |
| `400` | `bad_request` | пустой файл; неподдерживаемое расширение/имя файла; ошибка безопасного сохранения |
| `404` | `not_found` | документа нет у этого предприятия (в том числе чужой `document_id`) |
| `409` | `conflict` | документ с таким же SHA-256 уже есть у предприятия; документ уже `processing` или `processed` |
| `413` | `payload_too_large` | размер загруженного файла больше `KNOWLEDGE_MAX_UPLOAD_BYTES` |
| `422` | — | невалидный `enterprise_id`, `id`, `offset`, `limit`, `title`, тело запроса |
| `502` | `upstream_error` | S3 недоступен при загрузке; LLM вернул ошибку/невалидный ответ |
| `503` | `service_unavailable` | MinerU не настроен; LLM не настроен (но контекст есть) |
| `504` | `upstream_timeout` | таймаут запроса к LLM |

Ошибки MinerU во время фоновой обработки **не** возвращаются HTTP-ответом:
документ помечается `failed`, `error_message` содержит безопасное сообщение.

---

## 2. Служебные эндпоинты

### 2.1 `GET /health`

Liveness-проверка. **Не проверяет** БД, S3, MinerU и LLM — только то, что
приложение отвечает.

**Ответ `200`:**

```json
{
  "status": "ok",
  "app": "Hackathon API",
  "version": "0.1.0"
}
```

`app` и `version` берутся из `APP_NAME` и `APP_VERSION`.

```bash
curl http://localhost:8000/health
```

### 2.2 `GET /`

Краткая информация о сервисе; исключён из OpenAPI (`include_in_schema=False`).

**Ответ `200`:**

```json
{
  "app": "Hackathon API",
  "docs": "/docs",
  "health": "/health"
}
```

---

## 3. Документы

### 3.1 `POST /api/v1/enterprises/{enterprise_id}/knowledge/documents`

Загрузить документ. `multipart/form-data`:

| Поле | Тип | Обязательно | Правила |
| --- | --- | --- | --- |
| `file` | file | да | расширение из `.pdf`, `.docx`, `.xlsx`, `.pptx`, `.html`, `.htm`, `.md`, `.txt`; размер ≤ `KNOWLEDGE_MAX_UPLOAD_BYTES` (по умолчанию 50 MiB) |
| `title` | string (form) | нет | до 500 символов; по умолчанию — имя файла без расширения |

Поведение:

1. читается не более `KNOWLEDGE_MAX_UPLOAD_BYTES + 1` байт; при превышении —
   `413`;
2. пустой файл — `400`;
3. `SHA-256` содержимого ищется у предприятия; дубликат — `409`;
4. файл сохраняется в `knowledge/external/<enterprise>/<sha256>_<safe-name>`;
5. при `S3_ENABLED=true` исходник зеркалируется в S3; ошибка S3 — `502`;
6. создаётся `knowledge_documents` со `status = "uploaded"`.

**Ответ `201`:**

```json
{
  "document": {
    "id": 1,
    "enterprise_id": "acme",
    "title": "Руководство по монтажу",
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
  -F "title=Руководство по монтажу"
```

Windows PowerShell: используйте `curl.exe` (алиас `curl` может указывать на
`Invoke-WebRequest`).

### 3.2 `GET /api/v1/enterprises/{enterprise_id}/knowledge/documents`

Список документов предприятия, новые первыми (`ORDER BY id DESC`).

Query: `offset` (по умолчанию `0`), `limit` (по умолчанию `20`, максимум `100`).

**Ответ `200`:**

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

Зарегистрировать файлы, уже лежащие в **корне** `knowledge/external/` (legacy
flat inbox). Файлы в подкаталогах предприятий не сканируются — они уже
зарегистрированы при загрузке через API. Дубликаты по SHA-256 пропускаются.
Ошибки чтения файла и конфликт вставки увеличивают `skipped`. Ошибки S3 при
зеркалировании только логируются.

**Ответ `200`:**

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

Поставить в обработку пачку документов со `status = "uploaded"`.

Query: `limit` (по умолчанию `5`, от `1` до `20`). Если `MINERU_API_URL` не
задан — `503`. Для каждого документа вызывается `mark_processing`; конфликты
(документ уже `processing`/`processed`) молча пропускаются. На каждый
запланированный документ добавляется фоновая задача.

**Ответ `202`:**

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

Если обрабатывать нечего — `202` с `{"scheduled": []}`.

```bash
curl -X POST "http://localhost:8000/api/v1/enterprises/acme/knowledge/documents/process-pending?limit=5"
```

### 3.5 `GET /api/v1/enterprises/{enterprise_id}/knowledge/documents/{document_id}`

Один документ предприятия. Чужой id или несуществующий — `404`.

**Ответ `200`:** объект `KnowledgeDocumentRead` (см. §3.1).

```bash
curl "http://localhost:8000/api/v1/enterprises/acme/knowledge/documents/1"
```

### 3.6 `DELETE /api/v1/enterprises/{enterprise_id}/knowledge/documents/{document_id}`

Удалить документ. Удаляются чанки (FK `ON DELETE CASCADE`), локальный
`knowledge/processed/<id>/`; при `S3_ENABLED=true` best-effort удаляется префикс
`processed/<id>/`. Ошибки S3/ФС при удалении только логируются.

**Ответ `204`** без тела. Несуществующий/чужой — `404`.

```bash
curl -X DELETE "http://localhost:8000/api/v1/enterprises/acme/knowledge/documents/1"
```

### 3.7 `POST /api/v1/enterprises/{enterprise_id}/knowledge/documents/{document_id}/process`

Запустить обработку одного документа в фоне.

- `MINERU_API_URL` не задан — `503`;
- документ не найден/чужой — `404`;
- уже `processing` или `processed` — `409`;
- иначе статус становится `processing`, добавляется `BackgroundTasks`, ответ
  `202` с обновлённым документом.

**Ответ `202`:** объект `KnowledgeDocumentRead` со `status = "processing"`.

```bash
curl -X POST "http://localhost:8000/api/v1/enterprises/acme/knowledge/documents/1/process"
```

> Обработка выполняется в процессе API. Если процесс перезапустится во время
> обработки, документ может остаться в `processing`; автоматического recovery
> нет.

---

## 4. Поиск

### 4.1 `POST /api/v1/enterprises/{enterprise_id}/knowledge/search`

Лексический BM25-поиск по чанкам одного предприятия.

Тело:

```json
{
  "query": "монтаж датчика уровня топлива",
  "top_k": 8,
  "document_ids": [1, 2]
}
```

| Поле | Тип | Обязательно | Правила |
| --- | --- | --- | --- |
| `query` | string | да | 1–2000 символов; strip; пустой после strip → пустой результат |
| `top_k` | int или `null` | нет | 1–30; по умолчанию `RAG_TOP_K` (8) |
| `document_ids` | array или `null` | нет | до 50 id; ограничивает поиск документами предприятия |

Алгоритм: загрузить чанки предприятия (опционально только выбранных документов),
построить BM25 в памяти, отфильтровать `score < RAG_MIN_SCORE`, ограничить
`RAG_MAX_CHUNKS_PER_DOCUMENT` чанков на документ, взять `top_k`.

**Ответ `200`:**

```json
{
  "enterprise_id": "acme",
  "query": "монтаж датчика уровня топлива",
  "total": 2,
  "documents_used": 2,
  "results": [
    {
      "document_id": 1,
      "document_title": "Руководство по монтажу",
      "chunk_id": 17,
      "chunk_index": 3,
      "page": 12,
      "section": "Подключение датчика",
      "score": 7.423115,
      "content": "Подключите датчик к разъёму..."
    },
    {
      "document_id": 2,
      "document_title": "Регламент ТО",
      "chunk_id": 41,
      "chunk_index": 0,
      "page": 1,
      "section": "Проверка питания",
      "score": 2.104887,
      "content": "Перед проверкой питания убедитесь..."
    }
  ]
}
```

`score` — **сырой BM25**, не нормализован в 0..1 и не сравним между разными
запросами. `total` равен длине `results`; `documents_used` — число уникальных
документов в результатах.

```bash
curl -X POST "http://localhost:8000/api/v1/enterprises/acme/knowledge/search" \
  -H "Content-Type: application/json" \
  -d '{"query":"монтаж датчика уровня топлива","top_k":8}'
```

---

## 5. Grounded-ответ

### 5.1 `POST /api/v1/enterprises/{enterprise_id}/knowledge/ask`

Ответить на вопрос строго по найденным фрагментам.

Тело:

```json
{
  "question": "Как подключить датчик и проверить питание?",
  "top_k": 8,
  "document_ids": [1, 2]
}
```

| Поле | Тип | Обязательно | Правила |
| --- | --- | --- | --- |
| `question` | string | да | 1–4000 символов |
| `top_k` | int или `null` | нет | 1–30; по умолчанию `RAG_TOP_K` |
| `document_ids` | array или `null` | нет | до 50 id |

Поведение:

1. Выполняется тот же retrieval, что и в `/search`.
2. **Если фрагментов нет** — `200`, `insufficient: true`, текст отказа,
   `sources: []`, LLM **не вызывается**.
3. Если фрагменты есть, но `LLM_BASE_URL`/`LLM_MODEL` не настроены — `503`.
4. Контекст собирается из фрагментов: максимум 12 000 символов, каждый чанк
   обрезается до 2 000 символов, заголовок `[n] Документ: ...; страница: ...;
   раздел: ...`.
5. Вызов DeepSeek (OpenAI-compatible `/chat/completions`). Таймаут — `504`,
   ошибка провайдера — `502`, отсутствие конфигурации — `503`.
6. Если ответ LLM содержит `НЕДОСТАТОЧНО_ИНФОРМАЦИИ` или
   `INSUFFICIENT_INFORMATION` — `insufficient: true`, `sources: []`.
7. Иначе — ответ как есть, `insufficient: false`, `sources` — фрагменты,
   попавшие в контекст.

**Ответ `200` (успех):**

```json
{
  "enterprise_id": "acme",
  "question": "Как подключить датчик и проверить питание?",
  "answer": "Датчик подключается к разъёму, после чего проверяется питание [1][2].",
  "insufficient": false,
  "model": "deepseek-chat",
  "documents_used": 2,
  "retrieved_chunks": 4,
  "sources": [
    {
      "document_id": 1,
      "document_title": "Руководство по монтажу",
      "chunk_index": 3,
      "page": 12,
      "score": 7.423115,
      "excerpt": "Подключите датчик к разъёму..."
    }
  ]
}
```

**Ответ `200` (нет контекста, LLM не вызывался):**

```json
{
  "enterprise_id": "acme",
  "question": "Какая погода завтра?",
  "answer": "В базе знаний не найдено информации, достаточной для ответа на этот вопрос. Уточните формулировку или добавьте соответствующие документы.",
  "insufficient": true,
  "model": null,
  "documents_used": 0,
  "retrieved_chunks": 0,
  "sources": []
}
```

**Ответ `200` (LLM считает контекст недостаточным):**

```json
{
  "enterprise_id": "acme",
  "question": "Сколько стоит оборудование?",
  "answer": "В найденных документах недостаточно информации для достоверного ответа. Уточните вопрос или обратитесь к другим документам базы знаний.",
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
  -d '{"question":"Как подключить датчик и проверить питание?","top_k":8}'
```

> Цитаты `[n]` формирует LLM. Backend не парсит и не валидирует markers в
> `answer`; `sources` — это фрагменты, переданные в контекст, в порядке
> `[1], [2], ...`. Нумерация в тексте ответа может не совпасть с индексами
> `sources`, если модель ошиблась — это известное ограничение.

---

## 6. Сводка кодов ответов

| Код | Где используется |
| --- | --- |
| `200` | `GET /health`, `GET /`, список/получение документов, `sync`, `search`, `ask` |
| `201` | `POST /documents` |
| `202` | `POST /documents/process-pending`, `POST /documents/{id}/process` |
| `204` | `DELETE /documents/{id}` |
| `400` | пустой файл, неподдерживаемое расширение/имя |
| `404` | документ не найден у предприятия |
| `409` | дубликат содержимого, документ уже обрабатывается/обработан |
| `413` | превышен размер загрузки |
| `422` | ошибка валидации пути/query/тела/формы |
| `502` | S3 недоступен при upload; LLM вернул ошибку |
| `503` | MinerU/LLM не настроены |
| `504` | таймаут LLM |

---

## 7. Безопасность и границы

- **Аутентификации нет.** Заголовки `Authorization`/cookie не проверяются.
  `enterprise_id` — это просто параметр пути; любой клиент может обратиться к
  любому slug.
- **Изоляция предприятий** реализована на уровне данных: все запросы к
  документам/чанкам фильтруются по `enterprise_id` в SQL. Поэтому через
  `document_ids` или id в пути нельзя получить чанки другого предприятия,
  **если** знать только id. Но это не замена авторизации.
- **Загрузка ограничена** размером `KNOWLEDGE_MAX_UPLOAD_BYTES` и списком
  расширений; имена санитизируются, архивы MinerU распаковываются с защитой от
  path traversal и symlink.
- **Секреты** (LLM/S3/MinerU ключи) читаются только из окружения и не
  возвращаются в ответах; провайдерные тела ошибок не логируются.
- **CORS** по умолчанию разрешает frontend на `localhost:3000` и dev-порт `5173`.
- **Rate limiting, request id, идемпотентность** отсутствуют.

---

## 8. Требует уточнения

- Формат `created_at`/`updated_at` зависит от БД (SQLite/PostgreSQL) и
  сериализации Pydantic; в примерах показан ISO 8601.
- `model` в `/ask` — это `LLM_MODEL`; при отказе без вызова LLM он `null`.
- `documents_used` в `insufficient`-ответе от LLM считается по фрагментам,
  попавшим в контекст, и не равен нулю автоматически.
- Контракт не описывает `500`; при непредвиденной ошибке формат ответа
  определяется FastAPI и не гарантируется.
- Нет эндпоинтов для истории, настроек, фидбека, SSE, списка предприятий и
  чанков документа; frontend ожидает их в своём проектном контракте (см.
  [../frontend/integration.md](../frontend/integration.md)).

---

## Связанные документы

- [README.md](README.md)
- [data-model.md](data-model.md)
- [rag.md](rag.md)
- [configuration.md](configuration.md)
- [testing.md](testing.md)
