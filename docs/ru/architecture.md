[English](../en/architecture.md) | Русский

# Архитектура

Документ описывает систему целиком: из чего она состоит, как компоненты
взаимодействуют, какие данные где хранятся и что из заявленного реализовано.
Детали по слоям — в [backend/README.md](backend/README.md), контракт — в
[backend/api-contract.md](backend/api-contract.md), инфраструктура — в
[infrastructure/services.md](infrastructure/services.md).

---

## 1. Система в одном абзаце

Корпоративная RAG-система: пользователь загружает документы предприятий, backend
сохраняет исходники, отправляет их в MinerU, безопасно распаковывает результат,
нарезает текст на фрагменты и индексирует их в PostgreSQL. На вопрос система
ищет релевантные фрагменты лексическим BM25-поиском с изоляцией по предприятию,
подставляет их в промпт и просит DeepSeek ответить строго по контексту с
цитатами `[n]`. Если контекста нет — API честно отказывает, не вызывая LLM.

---

## 2. Контекст и границы

```mermaid
flowchart LR
    User["Пользователь<br/>браузер"] -->|"HTTP :3000"| FE["Frontend<br/>Next.js 16<br/>(мок-движок)"]
    User -->|"HTTP :8000 /docs"| API["Backend API<br/>FastAPI"]
    FE -.->|"пока НЕ подключён"| API

    API -->|"SQLAlchemy async"| DB[("PostgreSQL 17<br/>knowledge_*")]
    API -->|"boto3, S3 API :8333"| S3[("SeaweedFS<br/>external/, processed/")]
    API -->|"HTTP V1 Tasks API"| MinerU["MinerU<br/>:8000 внутри сети"]
    API -->|"HTTPS chat completions"| LLM["DeepSeek<br/>api.deepseek.com"]

    API -.->|"не используется"| QD[("Qdrant<br/>:6333 / :6334")]
```

На схеме сплошные стрелки — реальные вызовы в коде, пунктир — задел или
незавершённая интеграция. Frontend сейчас работает автономно на мок-движке и
сетевых запросов к API не делает.

**Внешние зависимости backend:**

| Зависимость | Обязательность | Назначение |
| --- | --- | --- |
| PostgreSQL / SQLite | обязательна | документы и чанки |
| MinerU API | обязательна для обработки, не для старта | парсинг PDF/DOCX/XLSX/PPTX/HTML/MD/TXT |
| DeepSeek (OpenAI-compatible) | обязательна для `/ask` при наличии контекста | генерация ответа |
| S3 (SeaweedFS) | опциональна (`S3_ENABLED`) | durable-копии исходников и ZIP MinerU |
| Qdrant | не используется | задел под векторный поиск |

---

## 3. Компоненты

### 3.1 Frontend

Next.js 16 (App Router) + React 19 + TypeScript + Tailwind v4 + HeroUI.
Четыре маршрута: `/` (чат), `/sources` (база знаний), `/sources/[id]`
(документ), `/settings` (настройки). Весь слой данных изолирован в
`frontend/lib/api.ts` и реализован как **мок-движок**: реальная нарезка `.md`/
`.txt`, локальный лексический поиск с IDF, честный отказ, имитация очереди
индексации и стриминга. Состояние — React Context + `useReducer` + persist в
`localStorage`. Демо-корпус: 9 документов по предприятиям `group`, `north`,
`south`, `logistics`, `service`.

Подробно: [frontend/README.md](frontend/README.md).

### 3.2 Backend API

FastAPI-приложение `backend/app/main.py`, префикс `/api/v1`, CORS, обработчик
доменных ошибок. Слои:

```mermaid
flowchart TB
    API["api/<br/>роуты, DI, ошибки"] --> SVC["services/<br/>сценарии, транзакции"]
    SVC --> REPO["repositories/<br/>SQLAlchemy-запросы"]
    REPO --> MODEL["models/<br/>ORM"]
    MODEL --> DB[("db/<br/>engine, session, Base")]
    SVC --> INT["integrations/<br/>MinerU, LLM, S3"]
    SVC --> KNOW["knowledge/<br/>storage, parser, chunking, BM25"]
    API -.-> SCHEMA["schemas/<br/>Pydantic-контракты"]
```

Правило зависимостей: `api → services → repositories → models/db`; внешние
HTTP-вызовы — только через `integrations/`; `knowledge/` — чистая логика без
сети и БД. Подробно: [backend/README.md](backend/README.md).

### 3.3 Хранилища

| Хранилище | Что хранит | Кто пишет |
| --- | --- | --- |
| PostgreSQL | `knowledge_documents`, `knowledge_chunks` | backend через SQLAlchemy |
| `knowledge/external/` (локально) | рабочий кэш исходников | backend |
| `knowledge/processed/` (локально) | распакованный результат MinerU | backend |
| SeaweedFS S3 | durable-копии `external/**`, `processed/<id>/mineru.zip` | backend при `S3_ENABLED=true` |
| Qdrant | ничего (не подключён) | — |

Локальный `knowledge/` — кэш; S3 — durable-слой. Если исходник потерян в кэше,
backend пытается восстановить его из S3. Подробно:
[backend/data-model.md](backend/data-model.md), [backend/rag.md](backend/rag.md).

---

## 4. Потоки данных

### 4.1 Ingestion: загрузка → чанки

```mermaid
sequenceDiagram
    autonumber
    participant C as Клиент
    participant API as Backend API
    participant FS as knowledge/
    participant S3 as SeaweedFS
    participant M as MinerU
    participant DB as PostgreSQL

    C->>API: POST /documents (multipart)
    API->>API: валидация enterprise_id, размера, расширения
    API->>FS: external/<enterprise>/<sha256>_<file>
    API->>S3: put external/...
    API->>DB: INSERT knowledge_documents (status=uploaded)
    API-->>C: 201 {"document": ...}

    C->>API: POST /documents/{id}/process
    API->>DB: status=processing
    API-->>C: 202 (фоновая задача)
    API->>M: create task → upload → poll → download ZIP
    M-->>API: ZIP
    API->>FS: безопасная распаковка processed/<id>/mineru/
    API->>API: extract_blocks → chunk_blocks
    API->>DB: DELETE+INSERT chunks, status=processed, chunk_count
    API->>S3: put processed/<id>/mineru.zip
```

Альтернативные входы: `POST /documents/sync` регистрирует файлы, уже лежащие в
корне `knowledge/external/`; `POST /documents/process-pending` ставит в очередь
пачку `uploaded`-документов. Обработка выполняется через FastAPI
`BackgroundTasks` в процессе API, без внешней очереди.

### 4.2 Query: поиск и ответ

```mermaid
sequenceDiagram
    autonumber
    participant C as Клиент
    participant API as Backend API
    participant DB as PostgreSQL
    participant BM as BM25 (в памяти)
    participant LLM as DeepSeek

    C->>API: POST /search {query, top_k?, document_ids?}
    API->>DB: SELECT chunks WHERE enterprise_id = ...
    API->>BM: построить индекс, rank
    BM-->>API: top-K фрагментов (лимит на документ)
    API-->>C: 200 results[]

    C->>API: POST /ask {question, top_k?, document_ids?}
    API->>DB: SELECT chunks WHERE enterprise_id = ...
    API->>BM: rank
    alt фрагментов нет
        API-->>C: 200 insufficient=true (LLM не вызывается)
    else контекст есть
        API->>LLM: system + user (фрагменты [1..n])
        LLM-->>API: текст с [n] или НЕДОСТАТОЧНО_ИНФОРМАЦИИ
        API-->>C: 200 answer, sources, insufficient
    end
```

Поиск **лексический**: BM25 по нормализованным русским/английским токенам,
без эмбеддингов. `score` — сырой BM25, не нормализован в 0..1. Подробно:
[backend/rag.md](backend/rag.md).

---

## 5. Backend: слои и ответственность

| Слой | Каталог | Ответственность |
| --- | --- | --- |
| HTTP | `app/api/` | роуты, DI (`deps.py`), маппинг `AppError → JSON` |
| Bounded context | `app/api/v1/endpoints/knowledge.py` | документы, поиск, RAG |
| Services | `app/services/` | сценарии, транзакции (`commit`/`rollback`), фоновые job-функции |
| Repositories | `app/repositories/` | SQLAlchemy-запросы, `flush`, без `commit` |
| Models | `app/models/` | ORM-модели |
| Schemas | `app/schemas/` | Pydantic-контракты API |
| DB | `app/db/` | engine, `async_sessionmaker`, `Base`, `init_db` |
| Integrations | `app/integrations/` | MinerU, LLM, S3 |
| Knowledge | `app/knowledge/` | storage, parser, chunking, BM25 |
| Core | `app/core/` | настройки, исключения, логирование |

Транзакцией владеет сервис; репозиторий только делает `flush`. Роут не выполняет
SQL и не содержит бизнес-логику. Это зафиксировано в
[backend/AGENTS.md](../../backend/AGENTS.md).

---

## 6. Развёртывание

```mermaid
flowchart TB
    subgraph Host["Хост (Docker Compose project corporate-rag)"]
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

- Корневой `compose.yaml` собирает три модуля: `infra/`, `backend/`,
  `frontend/`; см. [infrastructure/compose.md](infrastructure/compose.md).
- `docker compose up` поднимает `db`, `seaweedfs`, `qdrant`, `api`, `web`.
- MinerU включается профилем `mineru` и требует NVIDIA GPU.
- Порты по умолчанию: API `127.0.0.1:8000`, frontend `127.0.0.1:3000`,
  SeaweedFS `127.0.0.1:8333`, Qdrant `127.0.0.1:6333/6334`, MinerU
  `127.0.0.1:8001`.

---

## 7. Что реализовано, что частично, что нет

| Возможность | Статус | Комментарий |
| --- | --- | --- |
| Загрузка, список, удаление документов | ✅ | эндпоинты `/documents` |
| Регистрация файлов из `knowledge/external` | ✅ | `/documents/sync`, только плоский корень `external/` |
| Обработка через MinerU | ✅ | фоновые задачи, статусы `uploaded → processing → processed/failed` |
| Безопасная распаковка ZIP | ✅ | защита от path traversal и symlink, лимиты размера и числа файлов |
| Извлечение текста и чанкинг | ✅ | приоритет `structured_content.json` → `content_list` → Markdown |
| BM25-поиск | ✅ | Snowball-стемминг ru/en, стоп-слова, лимит чанков на документ |
| Grounded-ответ DeepSeek | ✅ | только по контексту, маркер отказа, `insufficient` |
| Изоляция по предприятию | 🟡 | фильтр в SQL есть; аутентификации и проверки прав нет |
| S3 durable-хранилище | ✅ | включается `S3_ENABLED`; при недоступности S3 загрузка отдаёт `502` |
| Фоновая обработка | 🟡 | `BackgroundTasks` в процессе API; нет очереди, ретраев и восстановления после рестарта |
| Групповой режим (все предприятия) | ⛔ | на backend отсутствует |
| История чатов, фидбек, настройки на сервере | ⛔ | только `localStorage` frontend |
| SSE-стриминг ответа | ⛔ | `/ask` возвращает готовый JSON; frontend имитирует стрим |
| Список предприятий | ⛔ | эндпоинта нет; slug задаётся клиентом |
| Список чанков документа | ⛔ | эндпоинта нет; `chunk_id` есть только в `/search` |
| Нормализованный score 0..1 | ⛔ | отдаётся сырой BM25 |
| Векторный поиск / rerank на Qdrant | ⛔ | Qdrant поднят, но не подключён |
| Аутентификация/авторизация | ⛔ | отсутствует |
| Миграции Alembic | ⛔ | таблицы создаются `Base.metadata.create_all` при старте |
| Frontend ↔ backend | ⛔ | frontend работает на мок-движке, сетевых вызовов нет |

---

## 8. Принятые решения и компромиссы

1. **BM25 вместо векторного поиска.** Просто, объяснимо, не требует внешней
   инфраструктуры и работает на русском/английском после стемминга. Минус —
   синонимы и перефразирования находит хуже эмбеддингов; индекс строится в
   памяти на каждый запрос по всем чанкам предприятия.
2. **Qdrant как задел.** Сервис поднят в `infra/`, чтобы позже добавить dense-
   поиск и rerank без изменения compose-структуры; сейчас приложение его не
   использует.
3. **S3 опционален.** Локальная разработка работает без SeaweedFS; в Docker
   S3 включён и хранит durable-копии. Локальный `knowledge/` — кэш.
4. **Фоновая обработка через `BackgroundTasks`.** Достаточно для хакатона и
   демо; нет персистентной очереди, ретраев и распределения по воркерам.
5. **`enterprise_id` в пути.** Простая модель мультитенантности без таблицы
   предприятий: slug проверяется по regex и хранится строкой на документах и
   чанках. Настоящая авторизация — следующий шаг.
6. **Документация — часть репозитория.** Изменения API/схемы/env/compose
   должны обновлять `docs/` в том же PR.

---

## 9. Требует уточнения

- `backend/README.md` в таблице переменных указывает дефолт `LLM_BASE_URL =
  https://api.deepseek.com/v1`, но в коде `app/core/config.py` значение по
  умолчанию — `None`; DeepSeek-URL задаётся в `.env.example`. Источник истины —
  код; см. [backend/configuration.md](backend/configuration.md).
- `frontend/notes/12-backend-integration.md` ссылается на коммит `2e1ef93` как
  на состояние backend; актуальный код проверен на коммите `648da1a`
  (документация влита в `main` merge-коммитом `c586550`). Документация сверена
  с `648da1a`.
- CORS по умолчанию разрешает `http://localhost:5173`, а frontend работает на
  `http://localhost:3000`; для реальной интеграции нужен `CORS_ORIGINS` с
  портом 3000. Это отмечено в [frontend/integration.md](frontend/integration.md).

---

## Связанные документы

- [backend/README.md](backend/README.md)
- [backend/api-contract.md](backend/api-contract.md)
- [backend/data-model.md](backend/data-model.md)
- [backend/rag.md](backend/rag.md)
- [frontend/README.md](frontend/README.md)
- [frontend/integration.md](frontend/integration.md)
- [infrastructure/compose.md](infrastructure/compose.md)
- [ci-cd.md](ci-cd.md)
