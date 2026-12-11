[English](../../en/backend/README.md) | Русский

# Backend — FastAPI, SQLAlchemy 2, MinerU, DeepSeek

Слоистый backend корпоративной RAG-системы: FastAPI, асинхронный SQLAlchemy 2,
Pydantic v2, PostgreSQL в Docker (SQLite локально), MinerU для разбора
документов, BM25 для поиска и DeepSeek для grounded-ответов.

- HTTP-контракт: [api-contract.md](api-contract.md)
- Модель данных: [data-model.md](data-model.md)
- RAG-конвейер: [rag.md](rag.md)
- Переменные окружения: [configuration.md](configuration.md)
- Тесты и проверки: [testing.md](testing.md)

---

## 1. Структура

```text
backend/
├── app/
│   ├── main.py                 # create_app, lifespan, CORS, exception handlers
│   ├── api/
│   │   ├── deps.py             # DI-провайдеры сервисов
│   │   ├── errors.py           # AppError -> JSON {detail, code}
│   │   ├── routes/health.py    # GET /health
│   │   └── v1/
│   │       ├── router.py
│   │       └── endpoints/knowledge.py
│   ├── core/                   # config.py, exceptions.py, logging.py
│   ├── db/                     # base.py, session.py, init_db.py
│   ├── integrations/           # llm.py, mineru.py, s3.py
│   ├── knowledge/              # storage.py, parser.py, chunking.py, search.py
│   ├── models/                 # knowledge.py
│   ├── repositories/           # knowledge.py
│   ├── schemas/                # health.py, knowledge.py
│   └── services/               # knowledge.py, knowledge_jobs.py, rag.py, retrieval.py
├── knowledge/                  # external/ и processed/ (не коммитятся)
├── tests/                      # pytest + httpx ASGI + in-memory SQLite
├── compose.yaml                # модуль Compose только для API
├── Dockerfile
├── pyproject.toml
├── uv.lock
├── .env.example                # переменные API для Docker
├── .env.local.example          # локальный uvicorn
└── AGENTS.md                   # правила работы для агентов
```

Точка входа: `app.main:app` (создаётся `create_app()`). В `lifespan`
настраивается логирование, создаются каталоги `knowledge/external` и
`knowledge/processed`, при `S3_ENABLED` проверяется/создаётся bucket, при
`AUTO_CREATE_TABLES=true` создаются таблицы, при завершении закрывается engine.

---

## 2. Слои и правила

```mermaid
flowchart TB
    API["api/<br/>HTTP, DI, маппинг ошибок"] --> SVC["services/<br/>сценарии, транзакции"]
    SVC --> REPO["repositories/<br/>SQL"]
    REPO --> MODEL["models/ + db/"]
    SVC --> INT["integrations/<br/>MinerU, LLM, S3"]
    SVC --> KNOW["knowledge/<br/>чистая логика"]
    API -.-> SCHEMA["schemas/<br/>Pydantic-контракты"]
```

| Слой | Правило |
| --- | --- |
| `api` | принимает запрос, валидирует схемой, вызывает сервис; не делает SQL и не содержит бизнес-логику |
| `services` | сценарии, владение транзакцией (`commit`/`rollback`) |
| `repositories` | только запросы SQLAlchemy; `flush`, но **не** `commit` |
| `models` | ORM-модели |
| `schemas` | Pydantic-контракты request/response |
| `integrations` | внешние HTTP/S3-клиенты; ошибки провайдера не утекают наружу |
| `knowledge` | storage, parser, chunking, BM25; без сети, БД и глобальных настроек |
| `core` | настройки, доменные исключения, логирование |

Правила подробно зафиксированы в [backend/AGENTS.md](../../../backend/AGENTS.md):
зависимости только вниз, ожидаемые ошибки — наследники `AppError`, для каждого
сценария есть Pydantic-схемы, новые настройки появляются вместе с кодом.

---

## 3. Быстрый старт

Требуется Python 3.12+ и [uv](https://docs.astral.sh/uv/). CI использует
Python 3.13.

```powershell
cd backend
Copy-Item .env.local.example .env
uv sync
uv run uvicorn app.main:app --reload
```

- Swagger UI: <http://localhost:8000/docs>
- ReDoc: <http://localhost:8000/redoc>
- Health: <http://localhost:8000/health>

Локально по умолчанию SQLite `./app.db`, таблицы создаются при старте,
каталоги `knowledge/` — автоматически. Для обработки документов нужен доступный
MinerU (`MINERU_API_URL`, по умолчанию `http://localhost:8001`). Без MinerU
загрузка, список, поиск и `/ask` по уже проиндексированным документам работают,
но обработка нового файла завершится ошибкой.

Запуск в Docker — из корня репозитория:

```powershell
Copy-Item infra/.env.example infra/.env
Copy-Item backend/.env.example backend/.env
Copy-Item frontend/.env.example frontend/.env
# заполнить LLM_API_KEY в backend/.env
docker compose up --build
```

---

## 4. API (кратко)

Все бизнес-эндпоинты строятся от предприятия:

```text
/api/v1/enterprises/{enterprise_id}/knowledge/...
```

| Метод | Путь | Назначение |
| --- | --- | --- |
| `POST` | `/documents` | загрузка файла (multipart: `file`, `title`) |
| `GET` | `/documents?offset=&limit=` | список документов предприятия |
| `POST` | `/documents/sync` | зарегистрировать файлы из `knowledge/external` |
| `POST` | `/documents/process-pending?limit=` | поставить пачку `uploaded` в обработку |
| `GET` | `/documents/{id}` | один документ |
| `DELETE` | `/documents/{id}` | удалить документ и результаты обработки |
| `POST` | `/documents/{id}/process` | обработать документ в фоне |
| `POST` | `/search` | найти фрагменты (BM25) |
| `POST` | `/ask` | grounded-ответ с цитатами |

Служебные: `GET /health`, `GET /`. Полные схемы, коды ошибок и curl-примеры —
в [api-contract.md](api-contract.md).

`enterprise_id` — slug `^[a-zA-Z0-9][a-zA-Z0-9_-]*$`, 1–64 символа, например
`acme`, `north`, `neft-south`. Документ, загруженный для одного предприятия,
недоступен по id для другого: все запросы фильтруются по `enterprise_id` в SQL.

---

## 5. Что реализовано

| Блок | Статус | Где |
| --- | --- | --- |
| CRUD документов | ✅ | `services/knowledge.py`, `repositories/knowledge.py` |
| Дедупликация по SHA-256 в рамках предприятия | ✅ | `UNIQUE (enterprise_id, content_hash)`, `409` |
| MinerU V1 Tasks API (create → upload → poll → download) | ✅ | `integrations/mineru.py` |
| Безопасная распаковка ZIP | ✅ | `knowledge/storage.py` |
| Парсинг `structured_content.json` / `content_list` / Markdown | ✅ | `knowledge/parser.py` |
| Чанкинг с перекрытием | ✅ | `knowledge/chunking.py` |
| BM25 (ru/en, Snowball) | ✅ | `knowledge/search.py` |
| Grounded-ответ DeepSeek с отказом | ✅ | `services/rag.py`, `integrations/llm.py` |
| S3 durable-копии (опционально) | ✅ | `integrations/s3.py` |
| Фоновая обработка | 🟡 | `services/knowledge_jobs.py`, FastAPI `BackgroundTasks` |
| Изоляция предприятий | 🟡 | фильтр в SQL есть, аутентификации нет |
| Групповой режим | ⛔ | отсутствует |
| История/фидбек/настройки | ⛔ | отсутствуют |
| SSE-стриминг | ⛔ | отсутствует |
| Чанки документа, справочник предприятий | ⛔ | отсутствуют |
| Qdrant/vector search | ⛔ | Qdrant не подключён |
| Alembic-миграции | ⛔ | создание таблиц через `create_all` |

---

## 6. Логирование и ошибки

- Логирование настраивается `app/core/logging.py` по `LOG_LEVEL`.
- Промпты и ответы LLM целиком не логируются; допустимы длины, id документов,
  статус и длительность.
- Ожидаемые ошибки — наследники `AppError` (`app/core/exceptions.py`) и
  возвращаются как `{"detail": "...", "code": "..."}`.
- Ошибки валидации FastAPI — стандартный `422` с `detail`-массивом.
- Ошибки MinerU/LLM/S3 оборачиваются в безопасные сообщения без URL, ключей и
  тела ответа провайдера.

Коды и их источники — в [api-contract.md](api-contract.md).

---

## 7. Тесты и проверки

```powershell
cd backend
uv run pytest
uv run pyright
uv run ruff check .
uv run ruff format --check .
```

Pyright — `strict` для каталога `app`; Ruff — `E`, `W`, `F`, `I`, `B`, `UP`,
`E501`, line-length 100. Тесты используют in-memory SQLite, временный каталог
`knowledge/`, фейковые LLM/S3/MinerU и не ходят в сеть. Подробно:
[testing.md](testing.md).

---

## 8. Перед production

Текущая реализация — хакатонная. Перед production как минимум нужно:

- добавить аутентификацию и авторизацию по предприятию (сейчас `enterprise_id`
  не проверяется);
- заменить `AUTO_CREATE_TABLES=true` и `Base.metadata.create_all()` на Alembic;
- вынести фоновую обработку в очередь (Celery/ARQ) с ретраями и
  восстановлением после рестарта;
- ограничить `CORS_ORIGINS` и `API_BIND` конкретным окружением;
- заменить in-memory BM25 на pgvector/поисковый движок для больших объёмов;
- настроить ротацию секретов, резервное копирование БД и S3.

---

## Связанные документы

- [api-contract.md](api-contract.md)
- [data-model.md](data-model.md)
- [rag.md](rag.md)
- [configuration.md](configuration.md)
- [testing.md](testing.md)
- [../architecture.md](../architecture.md)
