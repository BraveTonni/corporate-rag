# Backend — FastAPI + uv + Docker + RAG

Слоистый backend хакатона: FastAPI, асинхронный SQLAlchemy 2, Pydantic, uv,
PostgreSQL в Docker, MinerU для разбора документов и RAG-ответы по базе знаний.
Подсистема знаний реализована послойно: API, сервисы, репозитории, ORM, интеграции
MinerU/LLM и чистая логика поиска.

## Быстрый старт

### Docker (весь стек одной командой)

Нужен Docker с Compose v2.20+ (см. корневой [README](../README.md)). Из корня
репозитория:

```powershell
.\scripts\up.ps1        # Windows PowerShell
```

```sh
sh scripts/up.sh        # Linux, macOS, WSL, Git Bash
```

Скрипт сам создаёт `backend/.env` (и остальные env-файлы) из шаблонов и запускает
`docker compose up --build`. API будет доступен:

- API: <http://localhost:8000>
- Swagger: <http://localhost:8000/docs>
- ReDoc: <http://localhost:8000/redoc>
- Health: <http://localhost:8000/health>

Можно вручную, если скрипты не подходят:

```powershell
# из корня репозитория
Copy-Item infra/.env.example infra/.env
Copy-Item backend/.env.example backend/.env
Copy-Item frontend/.env.example frontend/.env
docker compose up --build
```

`api` собирается из [`Dockerfile`](Dockerfile), дожидается healthy `db` и
`seaweedfs`, создаёт таблицы (`AUTO_CREATE_TABLES=true`) и bucket в S3, а затем
отдаёт HTTP. `POSTGRES_*` и ключи `S3_*` приходят из `infra/.env` через корневой
compose; `backend/.env` задаёт настройки самого API. Для реальных ответов
`/ask` заполните `LLM_API_KEY` в `backend/.env` (когда контекст найден, `/ask` без
ключа вернёт `502`).
Разбор документов требует доступного MinerU: локальный профиль
`--profile mineru` (нужен NVIDIA GPU) или внешний `MINERU_API_URL`.

### Локально без Docker

Нужны Python 3.12+ и [uv](https://docs.astral.sh/uv/) (в CI и Docker закреплён
uv 0.12.5; версия Python в CI — 3.13).

```powershell
cd backend
Copy-Item .env.local.example .env
uv sync
uv run uvicorn app.main:app --reload
```

На Linux/macOS вместо `Copy-Item` — `cp .env.local.example .env`.

Локально используется SQLite (`./app.db`), таблицы создаются при старте.
`DEBUG=true` включает SQL-логи и debug-режим FastAPI.
`knowledge/external` и `knowledge/processed` создаются автоматически.
Swagger — <http://localhost:8000/docs>, health — <http://localhost:8000/health>.

Для обработки документов локально нужен доступный MinerU API: укажите его в
`MINERU_API_URL` (по умолчанию `http://localhost:8001`). Без MinerU загрузка,
список документов и поиск работают, но обработка нового файла завершится ошибкой.

### Проверки перед коммитом

```powershell
uv run pytest --cov=app --cov-report=term-missing --cov-fail-under=100
uv run pyright
uv run ruff check .
uv run ruff format --check .
```

Покрытие `app/` в CI и по правилам репозитория — **100%**, поэтому `pytest`
запускается с `--cov-fail-under=100`.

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
│   ├── integrations/           # MinerU, LLM и S3-клиенты
│   ├── knowledge/              # storage, parser, chunking, BM25
│   ├── models/                 # SQLAlchemy-модели
│   ├── schemas/                # Pydantic-схемы
│   ├── repositories/           # запросы к БД
│   └── services/               # бизнес-логика и транзакции
├── knowledge/
│   ├── external/               # исходные документы (не коммитятся)
│   ├── processed/              # результаты MinerU (не коммитятся)
│   └── README.md
├── scripts/                    # mineru_batch.py, patch_pip_sbom.py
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
Запуск API отдельно через `cd backend && docker compose up --build` требует,
чтобы `POSTGRES_*` и `S3_*` были заданы в `backend/.env`: модульный compose
ссылается на них, но шаблон `.env.example` их не содержит (они приходят из
`infra/.env` при root-запуске).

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
  `LLM_MODEL`; ключ `LLM_API_KEY` нужен для авторизации у провайдера. В проекте
  используется DeepSeek через OpenAI-compatible endpoint `/chat/completions`
  (`https://api.deepseek.com/v1`, модель `deepseek-chat`). Ключ передаётся только
  через окружение. Ошибки и таймауты провайдера возвращаются как
  структурированные `502/504`, ключи и тела ответов провайдера не логируются.
- `knowledge/external` и `knowledge/processed` исключены из git и Docker-контекста.
- S3 (SeaweedFS в compose) хранит durable-копии исходников и ZIP-архивов MinerU;
  локальный `knowledge/` используется как рабочий кэш. Если исходник потерян,
  backend восстанавливает его из S3.

## API

### Служебные

| Метод | Путь | Описание |
| --- | --- | --- |
| `GET` | `/health` | Liveness и публичные возможности (`llm_configured`, `mineru_configured`, лимит загрузки) |
| `GET` | `/` | Краткая информация о сервисе |
| `GET` | `/api/v1/enterprises` | Справочник предприятий с количеством документов и фрагментов |

### База знаний

Все пути ниже начинаются с `/api/v1/enterprises/{enterprise_id}/knowledge`.
`enterprise_id = group` — агрегированный read-only режим по всем предприятиям
(список, поиск, ответ, чанки, статистика).

| Метод | Путь | Описание |
| --- | --- | --- |
| `POST` | `/documents` | Загрузить документ (`multipart/form-data`: `file`, `title`) |
| `GET` | `/documents?offset=0&limit=20` | Документы предприятия |
| `GET` | `/documents/{id}` | Документ |
| `DELETE` | `/documents/{id}` | Удалить документ и результаты обработки |
| `POST` | `/documents/sync` | Зарегистрировать файлы из `knowledge/external` |
| `POST` | `/documents/import-processed` | Зарегистрировать файлы, для которых уже есть `knowledge/processed/<slug>/mineru` |
| `POST` | `/documents/process-pending?limit=5` | Поставить загруженные документы в обработку |
| `POST` | `/documents/{id}/process` | Обработать документ в фоне |
| `POST` | `/documents/{id}/reprocess` | Переиндексировать документ (сбросить статус и запустить заново) |
| `GET` | `/documents/{id}/chunks?offset=0&limit=100` | Фрагменты документа с page/section/content |
| `GET` | `/stats` | Агрегированная статистика области |
| `POST` | `/search` | Найти релевантные фрагменты |
| `POST` | `/ask` | Ответить по нескольким документам с цитатами |
| `POST` | `/ask/stream` | SSE: `phase → sources → token → done` (или `error`) |

`enterprise_id` — slug из латиницы, цифр, `_` и `-`, например `acme`.
Документ, загруженный для одного предприятия, недоступен по id для другого.
Текстовые форматы (`.md`, `.txt`, `.html`, `.htm`) индексируются локально без
MinerU; для PDF/DOCX/XLSX/PPTX используется MinerU или готовый результат из
`knowledge/processed`.

### Загрузка конкурсного корпуса

Если в `knowledge/external` уже лежат исходники, а в `knowledge/processed` —
результаты MinerU, корпус регистрируется одной командой (после старта API):

```powershell
uv run python scripts/seed_corpus.py
```

Скрипт распределяет документы по предприятиям `mielta`, `smartagro` и
`agrodinamika` и вызывает `import-processed`, не запуская MinerU повторно.

### Автоматическая проверка (evaluation)

Пакетный прогон проверочного набора: загрузка `.xlsx`/`.jsonl`, дословная
отправка каждого вопроса, прогресс, устойчивость к сбоям одного вопроса и
экспорт `xlsx`/`csv`/`jsonl`.

| Метод | Путь | Назначение |
| --- | --- | --- |
| `POST` | `/enterprises/{id}/evaluations/runs` | загрузить файл и запустить прогон |
| `GET` | `/enterprises/{id}/evaluations/runs` | список прогонов |
| `GET` | `/enterprises/{id}/evaluations/runs/{run_id}` | прогресс и метрики |
| `GET` | `/enterprises/{id}/evaluations/runs/{run_id}/results` | строки результатов |
| `GET` | `/enterprises/{id}/evaluations/runs/{run_id}/export?format=xlsx` | скачать результат |
| `POST` | `/enterprises/{id}/evaluations/runs/{run_id}/rerun` | повторный прогон |

```powershell
curl.exe -X POST "http://localhost:8000/api/v1/enterprises/group/evaluations/runs" `
  -F "file=@проверочный_набор_вопросов.jsonl" -F "team=команда 3"
curl.exe "http://localhost:8000/api/v1/enterprises/group/evaluations/runs/1"
curl.exe -OJ "http://localhost:8000/api/v1/enterprises/group/evaluations/runs/1/export?format=xlsx"
```

Формат результата, правила 0/1/2, hit rate, таймауты и ограничения — в
[../docs/backend/evaluation.md](../docs/backend/evaluation.md).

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
| `APP_VERSION` | `0.1.0` | Версия приложения в `/health` |
| `APP_ENV` | `local` | `local`, `test`, `docker`, `production` |
| `DEBUG` | `false` | SQL-логи и debug-режим |
| `LOG_LEVEL` | `INFO` | Уровень логирования |
| `API_V1_PREFIX` | `/api/v1` | Префикс версии API |
| `DATABASE_URL` | `sqlite+aiosqlite:///./app.db` | DSN SQLAlchemy async |
| `AUTO_CREATE_TABLES` | `true` | Создавать таблицы при старте |
| `CORS_ORIGINS` | localhost:3000 и localhost:5173 | JSON-массив origin'ов |
| `KNOWLEDGE_DIR` | `./knowledge` | Корень raw/processed документов |
| `KNOWLEDGE_MAX_UPLOAD_BYTES` | 50 МБ | Максимальный размер загрузки |
| `KNOWLEDGE_CHUNK_SIZE` | `1200` | Размер чанка в символах |
| `KNOWLEDGE_CHUNK_OVERLAP` | `200` | Перекрытие чанков (меньше размера чанка) |
| `MINERU_API_URL` | `http://localhost:8001` | MinerU V1 API; в Docker — `http://mineru:8000` |
| `MINERU_API_KEY` | — | Ключ MinerU, если включена авторизация |
| `MINERU_TIER` | — | Опциональный tier задачи MinerU |
| `MINERU_TIMEOUT_SECONDS` | `900` | Общий таймаут обработки |
| `MINERU_POLL_INTERVAL_SECONDS` | `2` | Интервал опроса задачи MinerU |
| `S3_ENABLED` | `false` | Включить S3-compatible хранилище |
| `S3_ENDPOINT_URL` | `http://localhost:8333` | S3 endpoint (SeaweedFS); в Docker — `http://seaweedfs:8333` |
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
[`backend/.env.example`](.env.example)); локальный запуск — в
[`backend/.env.local.example`](.env.local.example). Общие `POSTGRES_*`/`S3_*` и
настройки инфраструктуры — в [`infra/.env.example`](../infra/.env.example).
Корневой оркестратор подключает эти файлы; отдельный корневой `.env` не нужен.

## Тесты и линтер

```powershell
uv run pytest --cov=app --cov-report=term-missing --cov-fail-under=100
uv run pyright
uv run ruff check .
uv run ruff format --check .
```

Pyright работает в строгом режиме (`typeCheckingMode = "strict"`, каталог `app`),
Ruff включает правила PEP8 (`E`, `W`, `E501`). Тесты используют отдельную
in-memory SQLite, временный каталог knowledge и подменяют MinerU/LLM/S3, поэтому
не ходят в сеть и не затрагивают реальные данные.
Каждый тест оформлен по принципу AAA: Arrange → Act → Assert.
Покрытие `app/` должно быть 100% — это проверяет и CI.

## CI/CD

Workflow GitHub Actions: [`.github/workflows/backend-ci.yml`](../.github/workflows/backend-ci.yml).

- запускается на push в `main`/`backend` и pull request при изменениях в
  `backend/**`, `frontend/**`, `infra/**`, корневом `compose.yaml` или workflow;
- ставит uv, зависимости, запускает `ruff`, `pyright` и `pytest` с гейтом
  покрытия 100%;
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
