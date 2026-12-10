# 06. Контракт с бэкендом

Документ для команды бэкенда: что именно фронтенд ждёт от API и как это связано с экранами. Сейчас всё это эмулирует `lib/api.ts`; после подключения бэкенда меняются только тела функций, сигнатуры и типы остаются.

> Фактический API бэкенда уже реализован и отличается от этого проектного контракта: см. [12-backend-integration.md](12-backend-integration.md). Этот документ остаётся референсом архитектуры и пожеланий фронтенда.

**Базовый URL:** `NEXT_PUBLIC_API_URL` (по умолчанию `http://localhost:8000`).
**Формат:** JSON UTF-8; ошибки — `{ "code": string, "message": string, "retryable": boolean, "request_id": string }`.
**Авторизация:** не реализована в прототипе; закладывается заголовок `Authorization: Bearer <token>`.
**Область данных:** параметр `scope` = `group` | `north` | `south` | `logistics` | `service`. `group` — вся группа компаний; остальные — одно предприятие.

---

## 1. Модель данных (совпадает с `lib/types.ts`)

| Тип | Поля | Примечание |
|---|---|---|
| `Enterprise` | `id`, `name`, `short` | справочник, отдаётся один раз |
| `Doc` | `id`, `name`, `kind` (`pdf/docx/md/txt`), `enterpriseId`, `size`, `pages`, `status`, `progress`, `stage`, `chunks`, `addedAt`, `error?` | `chunks` нужны для просмотра документа; список может отдавать без них |
| `Chunk` | `id`, `docId`, `index`, `page`, `section`, `text`, `tokens` | `id` стабилен, используется в deep link `?chunk=` |
| `Cite` | `n`, `chunkId`, `docId`, `enterpriseId`, `title`, `page`, `snippet`, `score` | `n` — номер маркера `[n]` в тексте ответа, начинается с 1 |
| `Message` | `id`, `role`, `text`, `cites`, `status`, `phase?`, `createdAt`, `feedback?`, `meta?` | `status`: `streaming/done/stopped/abstained/error` |
| `MessageMeta` | `model`, `latency`, `tokens`, `reason?` | показывается в «Деталях» |
| `Thread` | `id`, `title`, `messages`, `createdAt` | |
| `Settings` | `topK`, `threshold`, `rerank`, `chunkSize`, `overlap`, `model`, `temperature`, `maxTokens`, `prompt` | |

`score` — нормализованная релевантность **0..1**, одинаковая для dense/sparse/hybrid (фронтенд показывает проценты и сравнивает с порогом). Сырые скоры разных движков не отдавать.

---

## 2. Эндпоинты

### 2.1 Справочники и настройки

| Метод | Путь | Ответ |
|---|---|---|
| `GET` | `/api/enterprises` | `Enterprise[]` |
| `GET` | `/api/settings` | `Settings` |
| `PUT` | `/api/settings` | `Settings` (валидация: `overlap < chunkSize`, `topK ≤ 20`, `0 ≤ threshold ≤ 1`) |
| `GET` | `/api/models` | `{ id, label }[]` |

### 2.2 Документы

| Метод | Путь | Тело / параметры | Ответ |
|---|---|---|---|
| `GET` | `/api/documents?scope=&status=&q=&cursor=&limit=` | — | `{ items: Doc[], nextCursor }` (без `chunks`, но с `chunksCount`) |
| `POST` | `/api/documents` | multipart: `file`, `enterpriseId` | `Doc` со `status: "queued"`; дедупликация по хэшу → `error.code = "duplicate"` |
| `GET` | `/api/documents/{id}` | — | `Doc` с `chunks` (пагинация чанков при больших документах: `?chunkOffset=&chunkLimit=`) |
| `DELETE` | `/api/documents/{id}` | — | `204` |
| `POST` | `/api/documents/{id}/reindex` | `{ settings? }` | `Doc` со `status: "processing"` |
| `GET` | `/api/jobs?state=running` | — | `{ documents: Doc[] }` для очереди индексации |

Статусы индексации — конечный автомат: `queued → processing → ready | failed`; `stale` — документ изменён, индекс устарел. Поле `stage` — человекочитаемая подпись этапа («Читаю файл», «Режу на фрагменты», «Строю индекс»), её фронтенд показывает как есть.

Прогресс можно отдавать polling-ом (`GET /api/documents?status=processing` каждые 2 с) или событиями `GET /api/jobs/stream` (SSE). Прототип рассчитан на polling.

### 2.3 Поиск (опционально, для отладки)

| Метод | Путь | Тело | Ответ |
|---|---|---|---|
| `POST` | `/api/search` | `{ query, scope, topK, threshold, rerank }` | `{ rewrittenQuery?, results: Cite[], nearMiss: Cite[], maxScore }` |

### 2.4 Чат

| Метод | Путь | Тело | Ответ |
|---|---|---|---|
| `POST` | `/api/chat` | `{ threadId?, question, scope, settings }` | `text/event-stream` (см. §3) |
| `GET` | `/api/threads` | — | `Thread[]` (заголовки и время) |
| `GET` | `/api/threads/{id}` | — | `Thread` с сообщениями |
| `DELETE` | `/api/threads/{id}` | — | `204` |
| `POST` | `/api/messages/{id}/feedback` | `{ value: "up" \| "down" }` | `204` |
| `POST` | `/api/messages/{id}/stop` | — | `204` (сервер прекращает генерацию) |

Прерывание на клиенте — `AbortController` на `fetch`; сервер обязан прекратить работу по разрыву соединения.

---

## 3. Поток событий ответа (SSE)

`POST /api/chat` отвечает `text/event-stream`, заголовки: `Cache-Control: no-cache, no-transform`, `X-Accel-Buffering: no`.

Порядок строгий:

```
event: phase    {"phase":"retrieving"}
event: cites    {"cites":[{ "n":1, "chunkId":"ch_...", "docId":"doc_...", "enterpriseId":"north", "title":"SLA 2025.docx", "page":1, "snippet":"...", "score":0.74 }]}
event: phase    {"phase":"reranking"}          // только если rerank=true
event: phase    {"phase":"generating"}
event: token    {"delta":"Выручка "}
event: token    {"delta":"группы "}
...
event: usage    {"model":"rag-base","latency":1840,"tokens":96}
event: done     {"finishReason":"stop"}        // stop | length | abstained
```

Требования:

- `cites` приходят **до** первого `token`, чтобы чипы не появлялись задним числом.
- `citationIndex`/`n` в объектах совпадают с маркерами `[n]` в тексте ответа.
- При отказе: `cites: []`, затем текст отказа, `done.finishReason = "abstained"`; причина — в `usage.reason` (`no_relevant_chunks` / `threshold_not_met` / `insufficient_context`).
- При ошибке — `event: error {"code":"llm_timeout","message":"...","retryable":true}` и закрытие потока. Фронтенд покажет Retry и сохранит полученный текст.
- `Content-Type` обязателен; heartbeat-комментарий `: ping` раз в 15 с допустим.

---

## 4. Как экраны используют API

| Экран | Запросы |
|---|---|
| Чат | `POST /api/chat` (SSE), `GET /api/threads`, `POST /api/messages/{id}/feedback` |
| База знаний | `GET /api/documents?scope=`, `POST /api/documents`, `POST /api/documents/{id}/reindex`, `DELETE /api/documents/{id}`, `GET /api/jobs` |
| Документ | `GET /api/documents/{id}` |
| Настройки | `GET/PUT /api/settings`, `GET /api/models` |
| Шапка | `GET /api/enterprises` |

## 5. Чек-лист интеграции

- [ ] CORS для `http://localhost:3000` или прокси через `next.config.ts` `rewrites`.
- [ ] `score` в 0..1, `n` с 1, `page` с 1.
- [ ] Порог и top-K применяются на бэкенде; при пустом результате вернуть честный отказ, а не ответ «из головы».
- [ ] `enterpriseId` обязателен у документа и у цитаты; фильтрация по `scope` на бэкенде.
- [ ] Стрим не буферизуется прокси (см. заголовки выше).
- [ ] Ошибки парсинга возвращаются как `Doc.status = "failed"` + `error`, а не HTTP 500 на весь запрос.
- [ ] Идентификаторы стабильны между переиндексациями: `docId` не меняется, `chunkId` может меняться — старые цитаты должны открывать документ, даже если чанк исчез.
