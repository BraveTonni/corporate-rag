[English](../../en/frontend/integration.md) | Русский

# Интеграция frontend ↔ backend

Статус: **подключено**. Frontend работает с реальным API
(`NEXT_PUBLIC_API_MODE=auto|backend`), мок-движок остаётся fallback'ом, если
backend недоступен. Клиент — [`frontend/lib/backend.ts`](../../../frontend/lib/backend.ts),
маппинг — [`frontend/lib/sdk/mapping.ts`](../../../frontend/lib/sdk/mapping.ts),
фасад — [`frontend/lib/api.ts`](../../../frontend/lib/api.ts).

Реализовано: список предприятий, групповой режим (агрегация на сервере),
документы, загрузка/обработка/переиндексация/удаление, фрагменты документа,
поиск, `/ask` и SSE `/ask/stream` (`phase → sources → token → done`), fallback
на поисковый ответ при недоступной LLM.

Ниже сохранён исходный проектный разбор контракта и истории решения; разделы
«разрывы» и «план» описывают состояние до подключения.

Источник истины по API — код backend; проектные ожидания frontend из
[`frontend/notes/06-backend-contract.md`](../../../frontend/notes/06-backend-contract.md)
остаются референсом, но фактический API отличается.

---

## 1. Что уже есть

| Слой | Состояние |
| --- | --- |
| Backend HTTP API | ✅ реализован: `/api/v1/enterprises/{enterprise_id}/knowledge/...` |
| Backend обработка документов | ✅ MinerU + чанки + BM25 |
| Backend grounded-ответ | ✅ DeepSeek, `insufficient` |
| Frontend UI | ✅ 4 экрана, состояние, мок-поиск и стрим |
| Frontend сетевой клиент | ⛔ отсутствует |
| Переключатель mock/backend | ⛔ отсутствует |
| `NEXT_PUBLIC_API_URL` | ⛔ в коде не используется (только в заметках) |

Фактический backend-контракт кратко:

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

Полные схемы — [../backend/api-contract.md](../backend/api-contract.md).

---

## 2. Маппинг моделей

### 2.1 Документы

| Frontend (`lib/types.ts`) | Backend | Правило |
| --- | --- | --- |
| `id: string` | `id: number` | синтезировать `be:{enterprise_id}:{id}`, обратное разбиение — в адаптере |
| `enterpriseId` | `enterprise_id` | как есть; slug'и предприятий — из конфига/справочника |
| `name` | `title` или `source_filename` | приоритет `title` |
| `kind` | — | из расширения `source_filename`; неизвестное → `txt` |
| `size` | — | `0` (поля нет в API) |
| `pages` | — | `max(page)` по фрагментам либо `chunk_count`, пока чанков нет |
| `status` | `uploaded/processing/processed/failed` | `uploaded → queued`, `processing → processing`, `processed → ready`, `failed → failed` |
| `progress`, `stage` | — | вычисляются на клиенте по статусу/polling |
| `chunks` | — | `[]` до появления chunks-endpoint |
| `error` | `error_message` | как есть (уже безопасное сообщение) |
| `addedAt` | `created_at` | ISO 8601 |
| — | `chunk_count` | использовать для `pages`/счётчиков |

### 2.2 Поиск и ответ

| Frontend (`Cite`) | Backend (`/search` / `/ask`) | Правило |
| --- | --- | --- |
| `n` | порядок `sources[]` | `1..n`, совпадает с `[n]` в промпте |
| `chunkId` | `chunk_id` (search) / `chunk_index` (ask) | для ask синтезировать `be:{doc_id}:{chunk_index}`, `chunk_id` в ask нет |
| `docId` | `document_id` | `be:{enterprise}:{document_id}` |
| `enterpriseId` | — | для search/ask в ответе **нет** `enterprise_id` у источника; брать из запроса/документа |
| `title` | `document_title` | как есть |
| `page` | `page` | `?? 1` |
| `snippet` | `excerpt` (ask) / `content` (search) | как есть; у ask excerpt ≤ 400 символов |
| `score` | `score` | **сырой BM25**; нормализовать: `score / max(scores)` для отображения 0..1 |

| Frontend (`Answer`) | Backend (`/ask`) | Правило |
| --- | --- | --- |
| `text` | `answer` | как есть |
| `cites` | `sources` | маппинг выше |
| `abstained` | `insufficient` | прямое отображение |
| `reason` | — | выводить из `insufficient` и наличия `sources`; точной причины нет |
| `maxScore` | — | вычислять на клиенте по `sources[].score` |
| `Message.meta.model` | `model` | как есть |
| `Message.meta.tokens` | — | нет; можно считать локально |
| `Message.meta.latency` | — | измерять на клиенте |
| — | `documents_used`, `retrieved_chunks` | показывать «источников: N» |

### 2.3 Статусы

```text
backend uploaded   → frontend queued
backend processing → frontend processing
backend processed  → frontend ready
backend failed     → frontend failed
frontend stale     → backend не отдаёт (используется только моком)
```

`progress` и `stage` backend не отдаёт: их нужно вычислять из статуса, а
`stage` — подставлять человекочитаемые подписи на клиенте.

---

## 3. Разрывы (что не сходится)

| Ожидание frontend | Факт backend | Статус | Влияние |
| --- | --- | --- | --- |
| Группа компаний как область | только `enterprise_id`; агрегата нет | ⛔ | групповой режим не работает без доработки backend |
| SSE-стриминг токенов | `/ask` отдаёт готовый JSON | ⛔ | нужен `ask/stream` или клиентская имитация печати |
| `GET /api/v1/enterprises` | эндпоинта нет | ⛔ | нечем наполнить `ScopePicker` |
| `GET /documents/{id}/chunks` | эндпоинта нет | ⛔ | страница документа не покажет фрагменты |
| `score` 0..1 | сырой BM25 | ⛔ | нормализовать на клиенте или добавить `score_max` |
| `kind`, `size`, `pages` | только `source_filename`, `chunk_count` | 🟡 | выводить из расширения/чанков |
| `title`/`source_filename` | есть | ✅ | — |
| `error_message` | есть | ✅ | — |
| История, настройки, фидбек | эндпоинтов нет | ⛔ | остаются в `localStorage` |
| Upload + process | есть | ✅ | можно подключить |
| CORS для `localhost:3000` | дефолт/пример уже включает `3000` | ✅ | можно подключать |
| Нормализация/валидация цитат | backend не валидирует `[n]` | 🟡 | UI не должен утверждать, что маркер проверен |

---

## 4. План подключения

```mermaid
sequenceDiagram
    autonumber
    participant UI as React UI
    participant A as lib/api.ts (адаптер)
    participant B as Backend FastAPI

    UI->>A: query(docs, question, settings)
    A->>B: POST /api/v1/enterprises/{id}/knowledge/ask
    B-->>A: {answer, insufficient, sources, ...}
    A->>A: toCite()/toAnswer(), normalize score
    A-->>UI: Answer
    UI->>UI: локальная имитация фаз/печати
```

### Этап A — адаптер без изменений backend

1. Добавить `lib/backend.ts` — типизированный клиент:
   `health`, `listDocuments`, `uploadDocument`, `processDocument`,
   `deleteDocument`, `syncDocuments`, `search`, `ask`.
2. База URL — `NEXT_PUBLIC_API_URL` (по умолчанию `http://localhost:8000`);
   префикс `/api/v1`; `enterprise_id` — в пути.
3. Мапперы `toDoc`, `toCite`, `toAnswer` по §2; нормализовать score и статусы.
4. В `lib/api.ts` добавить переключатель `NEXT_PUBLIC_API_MODE=mock|backend`
   с сохранением сигнатур (`read`, `index`, `query`, `stream`, `draft`,
   `failed`).
5. Загрузка: `POST /documents` → `POST /documents/{id}/process` → polling
   `GET /documents` каждые ~2 с до `processed/failed`.
6. Чат: `POST /ask`; пока ответа нет — показывать фазы из `stages.ts`, затем
   прогрессивно рендерить готовый текст. При `insufficient` — существующий
   отказ; sources пусты.
7. Историю, настройки, фидбек оставить в `localStorage`; из настроек на backend
   передавать только `top_k` (и `document_ids`, если появятся).
8. Ошибки: `502/503/504` → состояние `error` с Retry; `413` → сообщение о
   размере; `409` → «документ уже загружен»; `422` → подсветить поле.

### Этап B — доработки backend

1. `GET /api/v1/enterprises` — справочник предприятий для `ScopePicker`.
2. Групповой режим: `enterprise_id=group` с серверным объединением либо
   отдельный endpoint; в `sources` добавить `enterprise_id`.
3. SSE `POST .../knowledge/ask/stream` с событиями
   `phase → sources → token → done`.
4. `GET .../documents/{id}/chunks` с `chunk_index`, `page`, `section`,
   `content` — для страницы документа и deep link.
5. `score_max` или нормализованный `score`; опционально `size`, `kind`,
   `pages` в документе.
6. Добавить `http://localhost:3000` в `CORS_ORIGINS` (и/или документацию по
   прокси).

### Этап C — проверка

- пройти демо-сценарий на реальных документах;
- проверить изоляцию предприятий (документ чужого предприятия → `404`);
- проверить отказ без контекста (LLM не вызывается);
- проверить `insufficient` от LLM;
- проверить CORS из браузера;
- убрать seed-документы из рабочего режима (оставить только для mock).

---

## 5. Ограничения и риски

1. **Порог релевантности.** UI использует `threshold` 0..1; backend фильтрует
   по сырому `RAG_MIN_SCORE=0.01` и не принимает порог из запроса. Перенос
   порога на backend или нормализация score — отдельное решение.
2. **Chunk size.** Настройки frontend (по умолчанию 512/64) не влияют на
   backend (1200/200); параметры чанкинга задаются только env backend.
3. **Идентификаторы.** `chunk_id` меняется при переиндексации; deep link
   `?chunk=` должен корректно открывать документ, даже если чанк исчез.
4. **Цитаты.** Backend не проверяет, что `[n]` в ответе соответствует
   `sources`; UI не должен выдавать это за гарантию.
5. **Безопасность.** Аутентификации нет; `enterprise_id` можно подставить
   любой. Нельзя считать текущую схему защитой данных при публичном доступе.
6. **Сеть.** Frontend не делает запросов, поэтому CORS/ошибки/таймауты пока не
   проверены вживую.

---

## 6. Проверка API вручную

```powershell
curl.exe http://localhost:8000/health
curl.exe "http://localhost:8000/api/v1/enterprises/acme/knowledge/documents?limit=5"
curl.exe -X POST "http://localhost:8000/api/v1/enterprises/acme/knowledge/search" `
  -H "Content-Type: application/json" `
  -d '{\"query\":\"монтаж датчика\",\"top_k\":5}'
curl.exe -X POST "http://localhost:8000/api/v1/enterprises/acme/knowledge/ask" `
  -H "Content-Type: application/json" `
  -d '{\"question\":\"Как подключить датчик?\"}'
```

CORS проверяется из браузера на `http://localhost:3000`; при ошибке preflight
правится `CORS_ORIGINS` на backend, код frontend не меняется.

---

## 7. Требует уточнения

- Какие `enterprise_id` соответствуют реальным предприятиям и как они
  соотносятся с демо-корпусом (`group`, `north`, `south`, `logistics`,
  `service`)?
- Нужен ли групповой режим на backend или frontend будет веером запросов по
  предприятиям?
- Будет ли SSE `/ask/stream` или на демо допустима клиентская имитация печати?
- Появится ли `GET /documents/{id}/chunks` и поля `size`/`kind`/`pages`?
- Какой `CORS_ORIGINS` будет в общем окружении?
- Нужна ли аутентификация до подключения frontend к реальным данным?

---

## Связанные документы

- [README.md](README.md)
- [../backend/api-contract.md](../backend/api-contract.md)
- [../backend/rag.md](../backend/rag.md)
- [`frontend/notes/12-backend-integration.md`](../../../frontend/notes/12-backend-integration.md)
