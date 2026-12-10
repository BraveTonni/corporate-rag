# 12. Фактический API бэкенда и план интеграции

После rebase на `origin/backend` (коммит `2e1ef93`) бэкенд уже реализован: FastAPI, слоистая архитектура, MinerU, S3, Qdrant-заготовка, DeepSeek через OpenAI-compatible API. Этот документ фиксирует **фактический** контракт и маппинг на наш фронтенд. Проектные ожидания в [06-backend-contract.md](06-backend-contract.md) остаются референсом, но источник истины — код бэкенда и `backend/README.md`.

---

## 1. Что уже есть на бэкенде

**База:** `http://localhost:8000`, префикс `/api/v1`, Swagger — `/docs`.

| Метод | Путь | Назначение |
|---|---|---|
| `GET` | `/health` | liveness |
| `GET` | `/` | информация о сервисе |
| `POST` | `/api/v1/enterprises/{enterprise_id}/knowledge/documents` | загрузка файла (multipart: `file`, `title`) |
| `GET` | `…/knowledge/documents?offset=&limit=` | список документов предприятия |
| `GET` | `…/knowledge/documents/{id}` | документ |
| `DELETE` | `…/knowledge/documents/{id}` | удалить документ |
| `POST` | `…/knowledge/documents/sync` | зарегистрировать файлы из `knowledge/external` |
| `POST` | `…/knowledge/documents/process-pending?limit=` | поставить пачку в обработку |
| `POST` | `…/knowledge/documents/{id}/process` | обработка одного документа (фон) |
| `POST` | `…/knowledge/search` | поиск фрагментов (BM25) |
| `POST` | `…/knowledge/ask` | grounded-ответ по нескольким документам |

**Предприятие** — slug `^[a-zA-Z0-9][a-zA-Z0-9_-]*$`, передаётся в пути каждого запроса. Документ другого предприятия недоступен даже по id.

**Статусы документа:** `uploaded`, `processing`, `processed`, `failed`.

**Документ (ответ):** `{ id: int, enterprise_id, title, source_filename, status, chunk_count, error_message?, created_at, updated_at }`.

**Поиск:** `POST /search { query, top_k?, document_ids? }` → `{ enterprise_id, query, total, documents_used, results: [{ document_id, document_title, chunk_id, chunk_index, page?, section?, score, content }] }`. `score` — **сырой BM25** (например `7.42`), не нормализован.

**Ответ:** `POST /ask { question, top_k?, document_ids? }` → `{ enterprise_id, question, answer, insufficient, model?, documents_used, retrieved_chunks, sources: [{ document_id, document_title, chunk_index, page?, score, excerpt }] }`. Если релевантных фрагментов нет — отказ **без вызова LLM**; если LLM считает контекст недостаточным — `insufficient: true`.

**Ошибки:** `{ detail, code }`; 404/422 — стандартные, ошибки LLM — `502/504`, без утечки деталей провайдера.

**CORS:** настроен через `CORS_ORIGINS` (env), по умолчанию проверь `backend/.env.example` — для фронта нужно добавить `http://localhost:3000`.

## 2. Чего в бэкенде пока нет

| Ожидание фронтенда | Факт | Влияние |
|---|---|---|
| Группа компаний как область поиска | только `enterprise_id`; агрегата «все предприятия» нет | 🚨 групповой режим не работает без доработки |
| Стриминг ответа (SSE, токены по мере генерации) | `/ask` возвращает готовый JSON | 🚨 наш чат стримит токены; нужен `ask/stream` или клиентская имитация |
| Список предприятий | эндпоинта нет, slug'и задаются извне | 🚨 нечем наполнить `ScopePicker` |
| Список фрагментов документа | эндпоинта нет; `chunk_id` есть только в `/search` | 🟡 страница документа не покажет чанки |
| Нормализованный скор 0..1 | сырой BM25 | 🟡 проценты в UI считать от максимума ответа |
| Тип/размер/страницы документа | только `source_filename` и `chunk_count` | 🟡 тип — из расширения, страницы — из `page` фрагментов |
| Настройки, история, фидбек, чаты | эндпоинтов нет | 🟢 остаются клиентскими (persist в localStorage) |

## 3. Маппинг фронтенд ↔ бэкенд

### Документы

| Фронтенд (`lib/types.ts`) | Бэкенд | Правило |
|---|---|---|
| `id: string` | `id: number` | `be:{enterprise}:{id}`, обратное разбиение в адаптере |
| `enterpriseId` | `enterprise_id` | как есть; slug'и предприятий вынести в конфиг |
| `name` | `title` или `source_filename` | `title` |
| `kind` | — | из расширения `source_filename`; неизвестное → `"txt"` |
| `size` | — | `0` (или добавить в схему бэкенда) |
| `pages` | — | `max(page)` по фрагментам либо `chunk_count` пока нет чанков |
| `status` | `uploaded/processing/processed/failed` | `uploaded→queued`, `processing→processing`, `processed→ready`, `failed→failed` |
| `progress`, `stage` | — | вычисляются на фронте по статусу/polling |
| `chunks` | — | `[]` до появления `/chunks`; страница документа показывает метаданные и цитаты |
| `error` | `error_message` | как есть |

### Поиск и ответ

| Фронтенд | Бэкенд | Правило |
|---|---|---|
| `Cite.n` | порядок `sources[]` | `1..n`, совпадает с `[n]` в `answer` |
| `Cite.docId` | `document_id` | `be:{enterprise}:{document_id}` |
| `Cite.title` | `document_title` | как есть |
| `Cite.page` | `page` | `?? 1` |
| `Cite.snippet` | `excerpt` (ask) / `content` (search) | как есть |
| `Cite.score` | `score` | `score / max(scores)` для отображения в 0..1 |
| `Cite.chunkId` | `chunk_index` (search) / — (ask) | синтезировать `be:{doc}:{chunk_index}` |
| `Answer.text` | `answer` | как есть |
| `Answer.abstained` | `insufficient` | прямое отображение |
| `Message.meta.model` | `model` | как есть |
| `documents_used` | — | показывать «источников: N» |

## 4. План интеграции

### Этап A — адаптер (фронтенд, без изменений бэкенда)

1. `lib/backend.ts` — типизированный клиент: `health`, `listDocuments`, `uploadDocument`, `processDocument`, `deleteDocument`, `search`, `ask`; базовый URL из `NEXT_PUBLIC_API_URL` (по умолчанию `http://localhost:8000`).
2. Мапперы `toDoc`, `toCite`, `toAnswer` по §3; нормализация скора и статусов.
3. Переключатель `NEXT_PUBLIC_API_MODE=mock|backend` в `lib/api.ts`: сигнатуры сохраняются, компоненты не меняются.
4. Загрузка: `POST /documents` → `POST /documents/{id}/process` → polling `GET /documents` каждые 2 с до `processed/failed`. Очередь в UI уже есть.
5. Чат: `POST /ask`; пока ответа нет — показываем фазы из нашего `stages.ts`; ответ рендерим прогрессивно (типографика уже готова), при `insufficient` — существующий отказ.
6. История/настройки/фидбек остаются в `localStorage`; из настроек на бэкенд уходит только `top_k`.

### Этап B — доработки бэкенда (P0 для демо группы и стриминга)

1. `GET /api/v1/enterprises` — справочник предприятий для `ScopePicker`.
2. Групповой режим: `enterprise_id=group` с серверным объединением всех предприятий, либо `POST /api/v1/group/knowledge/ask`; в `sources` добавить `enterprise_id`, чтобы не смешивать компании.
3. SSE `POST …/knowledge/ask/stream`: события `phase → sources → token → done`, как в нашем `lib/stages.ts`.
4. `GET …/documents/{id}/chunks` — для страницы документа и подсветки цитаты.
5. Нормализованный `score` (0..1) либо `score_max` в ответе.

### Этап C — после доработок

- Переключить `NEXT_PUBLIC_API_MODE=backend`, убрать `lib/corpus.ts` из инициализации, оставить его только для `mock`.
- Прогнать демо-сценарий на реальных документах, проверить отказы и изоляцию предприятий.
- Обновить [06-backend-contract.md](06-backend-contract.md) фактическими полями и закрыть пункты в [08-compliance.md](08-compliance.md).

## 5. Вопросы к бэкенд-команде

1. Какие `enterprise_id` соответствуют предприятиям из выданного корпуса (slug'и и человекочитаемые названия)?
2. Планируется ли групповой режим на сервере или фронту делать веер запросов по предприятиям?
3. Будет ли SSE-стриминг `/ask` или на демо допустима клиентская имитация печати?
4. Появится ли `GET /documents/{id}/chunks` с `chunk_index`, `page`, `section`, `content`?
5. Можно ли добавить `score_max`/нормализацию и `size`/`kind`/`pages` в схему документа?
6. Какой `CORS_ORIGINS` выставлен в общем `infra/.env` (должен включать `http://localhost:3000`)?

## 6. Проверка доступности API

```powershell
curl.exe http://localhost:8000/health
curl.exe "http://localhost:8000/api/v1/enterprises/acme/knowledge/documents?limit=5"
curl.exe -X POST "http://localhost:8000/api/v1/enterprises/acme/knowledge/search" -H "Content-Type: application/json" -d '{\"query\":\"монтаж датчика\",\"top_k\":5}'
```

CORS проверяется из браузера на `http://localhost:3000`; если preflight падает — правится `CORS_ORIGINS` на бэкенде, код фронта не меняется.
