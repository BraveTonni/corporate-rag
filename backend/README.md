# Backend — FastAPI + uv + Docker + RAG

Слоистый backend хакатона: FastAPI, асинхронный SQLAlchemy 2, Pydantic, uv,
PostgreSQL в Docker, MinerU для разбора документов и RAG-ответы по базе знаний.
Подсистема знаний реализована послойно: API, сервисы, репозитории, ORM, интеграции
MinerU/LLM и чистая логика поиска.

## Структура

```text
backend/
├── app/
│   ├── main.py                 # приложение, lifespan, CORS
│   ├── api/                    # HTTP-слой
│   │   ├── deps.py             # DI-провайдеры
│   │   ├── errors.py           # доменные ошибки -> HTTP
│   │   ├── routes/health.py
│   │   └── v1/endpoints/
│   │       └── knowledge.py    # документы, поиск, RAG
│   ├── core/                   # конфиг, исключения, логирование
│   ├── db/                     # Base, engine, сессии, init_db
│   ├── integrations/           # MinerU и LLM HTTP-клиенты
│   ├── knowledge/              # storage, parser, chunking, BM25
│   ├── models/                 # SQLAlchemy-модели
│   ├── schemas/                # Pydantic-схемы
│   ├── repositories/           # запросы к БД
│   └── services/               # бизнес-логика и транзакции
├── knowledge/
│   ├── external/               # исходные документы (не коммитятся)
│   ├── processed/              # результаты MinerU (не коммитятся)
│   └── README.md
├── tests/                      # pytest + httpx + in-memory SQLite
├── AGENTS.md                   # правила работы для агентов
├── compose.yaml                # модуль Compose только для API
├── pyproject.toml
├── uv.lock
├── Dockerfile
├── .env.example                # переменные API для Docker
└── .env.local.example          # локальный uvicorn
```

Оркестрация всего стека — в корневом [`../compose.yaml`](../compose.yaml).
Инфраструктура — в [`../infra`](../infra/README.md).

Направление зависимостей:

```text
HTTP (api) -> services -> repositories -> models/db
                   ^
              schemas (валидация на границах)
```

- **api** принимает запрос, валидирует его схемой и вызывает сервис.
- **services** реализуют сценарии и управляют транзакциями (`commit`).
- **repositories** содержат только работу с БД.
- **integrations** инкапсулируют внешние HTTP-сервисы.
- **knowledge** — чистая логика хранения, парсинга, чанкинга и BM25.
- **models** — ORM, **schemas** — контракт API, **core** — настройки и ошибки.

## Локальный запуск

Требуется Python 3.12+ и [uv](https://docs.astral.sh/uv/).

```powershell
cd backend
Copy-Item .env.local.example .env
uv sync
uv run uvicorn app.main:app --reload
```

На Linux/macOS: `cp .env.example .env`.

- Swagger: <http://localhost:8000/docs>
- ReDoc: <http://localhost:8000/redoc>
- Health: <http://localhost:8000/health>

Локально используется SQLite (`./app.db`), таблицы создаются при старте.
`DEBUG=true` включает SQL-логи и debug-режим FastAPI.
`knowledge/external` и `knowledge/processed` создаются автоматически.

Для обработки документов локально нужен доступный MinerU API: укажите его в
`MINERU_API_URL` (по умолчанию `http://localhost:8001`). Без MinerU загрузка,
список документов и поиск работают, но обработка нового файла завершится ошибкой.

## Запуск в Docker

Полный стек собирается корневым [`compose.yaml`](../compose.yaml) из модулей
`infra/` и `backend/`:

```powershell
cd ..
Copy-Item infra\.env.example infra\.env
Copy-Item backend\.env.example backend\.env
Copy-Item frontend\.env.example frontend\.env
# заполнить LLM_API_KEY в backend/.env
docker compose up --build
```

Поднимаются `api` (порт 8000), `web` (frontend, порт 3000), `db` (PostgreSQL 17),
`seaweedfs` (S3) и `qdrant`. API дожидается готовности БД и S3 и создаёт
таблицы/bucket при старте. Данные PostgreSQL лежат в `infra/db/data/pgdata/`,
объекты S3 — в `infra/seaweedfs/data/`, Qdrant — в `infra/qdrant/data/`, каталог
`backend/knowledge` монтируется в API.

Запуск с MinerU (нужен NVIDIA GPU и Docker с поддержкой GPU):

```powershell
docker compose --profile mineru up --build
```

MinerU собирается из self-contained [`infra/mineru/Dockerfile`](../infra/mineru/Dockerfile):
официальная база vLLM + MinerU 4.x + скачанные модели. Первый build большой и
требует интернета; готовый образ можно передать через `MINERU_IMAGE`. Внутри
compose MinerU доступен как `http://mineru:8000`, снаружи — на
`http://localhost:8001`.

```powershell
docker compose down      # остановить
docker compose down -v   # остановить контейнеры (bind-данные остаются)
Remove-Item -Recurse -Force infra\db\data\pgdata   # удалить PostgreSQL вручную
```

Порт API задаётся `API_PORT` (по умолчанию 8000), привязка — `API_BIND`
(по умолчанию `127.0.0.1`; для доступа из сети используйте `0.0.0.0`).

## Как работает база знаний

```text
upload / sync
     |
     v
knowledge/external/<enterprise>/<hash>_<file>  +  S3 external/...
     |
     |  MinerU V1 HTTP API (create -> upload -> poll -> download ZIP)
     v
knowledge/processed/<document_id>/mineru/...   +  S3 processed/<id>/mineru.zip
     |
     |  extract_blocks -> chunk_blocks -> BM25 index in DB
     v
knowledge_chunks (enterprise_id, document_id, page, section, content)
     |
     v
POST /search -> top-K фрагментов с ограничением на документ
POST /ask    -> те же фрагменты + OpenAI-compatible LLM с цитированием
```

- Разделение по предприятиям обеспечивается `enterprise_id` на документах и
  чанках и фильтром на уровне SQL. Эндпоинты строятся от предприятия:
  `/api/v1/enterprises/{enterprise_id}/knowledge/...`.
- Поиск лексический (BM25) по нормализованным русским/английским токенам. В
  контекст попадают фрагменты из нескольких документов: на один документ
  действует лимит `RAG_MAX_CHUNKS_PER_DOCUMENT`.
- Если релевантных фрагментов нет, `/ask` возвращает отказ **без вызова LLM**.
  Если LLM считает контекст недостаточным, ответ помечается `insufficient=true`.
- LLM вызывается только при наличии контекста и настроенных `LLM_BASE_URL` и
  `LLM_MODEL`. В проекте используется DeepSeek через OpenAI-compatible endpoint
  `/chat/completions` (`https://api.deepseek.com/v1`, модель `deepseek-chat`).
  Ключ `LLM_API_KEY` передаётся только через окружение. Ошибки и таймауты
  провайдера возвращаются как структурированные `502/504`, ключи и тела ответов
  провайдера не логируются.
- `knowledge/external` и `knowledge/processed` исключены из git и Docker-контекста.
- S3 (SeaweedFS в compose) хранит durable-копии исходников и ZIP-архивов MinerU;
  локальный `knowledge/` используется как рабочий кэш. Если исходник потерян,
  backend восстанавливает его из S3.

## API

### Служебные

| Метод | Путь | Описание |
| --- | --- | --- |
| `GET` | `/health` | Liveness-проверка |
| `GET` | `/` | Краткая информация о сервисе |

### База знаний

Все пути ниже начинаются с `/api/v1/enterprises/{enterprise_id}/knowledge`.

| Метод | Путь | Описание |
| --- | --- | --- |
| `POST` | `/documents` | Загрузить документ (`multipart/form-data`: `file`, `title`) |
| `GET` | `/documents?offset=0&limit=20` | Документы предприятия |
| `GET` | `/documents/{id}` | Документ |
| `DELETE` | `/documents/{id}` | Удалить документ и результаты обработки |
| `POST` | `/documents/sync` | Зарегистрировать файлы из `knowledge/external` |
| `POST` | `/documents/process-pending?limit=5` | Поставить загруженные документы в обработку |
| `POST` | `/documents/{id}/process` | Обработать один документ в фоне |
| `POST` | `/search` | Найти релевантные фрагменты |
| `POST` | `/ask` | Ответить по нескольким документам с цитатами |

`enterprise_id` — slug из латиницы, цифр, `_` и `-`, например `acme`.
Документ, загруженный для одного предприятия, недоступен по id для другого.

### Примеры

Загрузка и постановка в обработку:

```powershell
curl.exe -X POST "http://localhost:8000/api/v1/enterprises/acme/knowledge/documents" `
  -F "file=@knowledge/external/manual.pdf" `
  -F "title=Руководство по монтажу"

curl.exe -X POST "http://localhost:8000/api/v1/enterprises/acme/knowledge/documents/1/process"
```

Массовая регистрация уже лежащих файлов и обработка:

```powershell
curl.exe -X POST "http://localhost:8000/api/v1/enterprises/acme/knowledge/documents/sync"
curl.exe -X POST "http://localhost:8000/api/v1/enterprises/acme/knowledge/documents/process-pending?limit=5"
```

Поиск:

```powershell
curl.exe -X POST "http://localhost:8000/api/v1/enterprises/acme/knowledge/search" `
  -H "Content-Type: application/json" `
  -d '{"query":"монтаж датчика уровня топлива","top_k":8}'
```

Ответ по нескольким документам:

```powershell
curl.exe -X POST "http://localhost:8000/api/v1/enterprises/acme/knowledge/ask" `
  -H "Content-Type: application/json" `
  -d '{"question":"Как подключить датчик и проверить питание?","top_k":8}'
```

Пример ответа:

```json
{
  "answer": "Датчик подключается к разъёму, после чего проверяется питание [1][2].",
  "insufficient": false,
  "model": "provided-model",
  "documents_used": 2,
  "retrieved_chunks": 4,
  "sources": [
    {
      "document_id": 1,
      "document_title": "Руководство по монтажу",
      "chunk_index": 3,
      "page": 12,
      "score": 7.42,
      "excerpt": "Подключите датчик к разъёму..."
    }
  ]
}
```

Если информации нет, API вернёт `insufficient: true`, пустой `sources` и текст
отказа; вымышленные сведения не генерируются.

Ожидаемые ошибки возвращаются в структурированном виде:

```json
{"detail": "Knowledge document with id=9999 not found", "code": "not_found"}
```

Некорректный запрос возвращает стандартный ответ FastAPI `422`.

## Переменные окружения

| Переменная | По умолчанию | Назначение |
| --- | --- | --- |
| `APP_NAME` | `Hackathon API` | Название приложения |
| `APP_ENV` | `local` | `local`, `test`, `docker`, `production` |
| `DEBUG` | `false` | SQL-логи и debug-режим |
| `LOG_LEVEL` | `INFO` | Уровень логирования |
| `API_V1_PREFIX` | `/api/v1` | Префикс версии API |
| `DATABASE_URL` | `sqlite+aiosqlite:///./app.db` | DSN SQLAlchemy async |
| `AUTO_CREATE_TABLES` | `true` | Создавать таблицы при старте |
| `CORS_ORIGINS` | localhost:5173 | JSON-массив origin'ов |
| `KNOWLEDGE_DIR` | `./knowledge` | Корень raw/processed документов |
| `KNOWLEDGE_MAX_UPLOAD_BYTES` | 50 МБ | Максимальный размер загрузки |
| `KNOWLEDGE_CHUNK_SIZE` | `1200` | Размер чанка в символах |
| `KNOWLEDGE_CHUNK_OVERLAP` | `200` | Перекрытие чанков |
| `MINERU_API_URL` | `http://localhost:8001` | MinerU V1 API |
| `MINERU_API_KEY` | — | Ключ MinerU, если включена авторизация |
| `MINERU_TIMEOUT_SECONDS` | `900` | Общий таймаут обработки |
| `S3_ENABLED` | `false` | Включить S3-compatible хранилище |
| `S3_ENDPOINT_URL` | `http://localhost:8333` | S3 endpoint (SeaweedFS) |
| `S3_ACCESS_KEY` | — | S3 access key |
| `S3_SECRET_KEY` | — | S3 secret key |
| `S3_BUCKET` | `corporate-rag` | Bucket для документов и архивов |
| `S3_REGION` | `us-east-1` | S3 region |
| `RAG_TOP_K` | `8` | Фрагментов в контексте по умолчанию |
| `RAG_MAX_CHUNKS_PER_DOCUMENT` | `3` | Лимит фрагментов одного документа |
| `RAG_MIN_SCORE` | `0.01` | Минимальный BM25-score |
| `LLM_BASE_URL` | `https://api.deepseek.com/v1` | DeepSeek OpenAI-compatible base URL |
| `LLM_API_KEY` | — | Ключ DeepSeek (выдаётся отдельно) |
| `LLM_MODEL` | `deepseek-chat` | Модель DeepSeek |
| `LLM_TIMEOUT_SECONDS` | `60` | Таймаут запроса к LLM |
| `LLM_TEMPERATURE` | `0.1` | Температура генерации |
| `LLM_MAX_TOKENS` | `1200` | Максимум токенов ответа |

Docker-переменные API задаются в `backend/.env` (шаблон
[`backend/.env.example`](.env.example)); общие `POSTGRES_*`/`S3_*` и настройки
инфраструктуры — в [`infra/.env.example`](../infra/.env.example). Корневой
оркестратор читает оба файла.

## Тесты и линтер

```powershell
uv run pytest
uv run pyright
uv run ruff check .
uv run ruff format --check .
```

Pyright работает в строгом режиме (`typeCheckingMode = "strict"`, каталог `app`),
Ruff включает правила PEP8 (`E`, `W`, `E501`). Тесты используют отдельную
in-memory SQLite, временный каталог knowledge и подменяют MinerU/LLM/S3, поэтому
не ходят в сеть и не затрагивают реальные данные.
Каждый тест оформлен по принципу AAA: Arrange → Act → Assert.

## CI/CD

Workflow GitHub Actions: [`.github/workflows/backend-ci.yml`](../.github/workflows/backend-ci.yml).

- запускается на push в `backend` и pull request при изменениях в `backend/**`,
  `infra/**` или корневом `compose.yaml`;
- ставит uv, зависимости, запускает `ruff`, `pyright` и `pytest`;
- проверяет `docker compose -f compose.yaml config` с модульными env-файлами,
  собирает Docker-образ API;
- сканирует образ через **Trivy** (`CRITICAL,HIGH`, `ignore-unfixed`), а конфигурацию
  Docker — отдельным config-сканом. Уязвимости образа с доступным исправлением
  валят job.

## Как добавить новую сущность

1. Модель в `app/models/`.
2. Схемы в `app/schemas/`.
3. Репозиторий в `app/repositories/`.
4. Сервис в `app/services/`.
5. Эндпоинты в `app/api/v1/endpoints/` и роутер в `app/api/v1/router.py`.
6. Провайдер зависимости в `app/api/deps.py`, тесты в `tests/`.

## Что заменить перед production

`AUTO_CREATE_TABLES=true` и `Base.metadata.create_all()` удобны для хакатона, но не
подходят для эволюции схемы. Перед production добавьте Alembic, выключите
`AUTO_CREATE_TABLES` и настройте миграции. Также:

- замените дефолтный пароль PostgreSQL и не коммитьте `.env`;
- ограничьте `CORS_ORIGINS` и `API_BIND` конкретным окружением;
- для больших объёмов замените in-memory BM25 на pgvector/поисковый движок;
- вынесите фоновую обработку в очередь (Celery/ARQ) с ретраями;
- добавьте аутентификацию и проверку прав на уровне предприятия.
