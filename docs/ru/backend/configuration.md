[English](../../en/backend/configuration.md) | Русский

# Конфигурация

Настройки backend читаются `pydantic-settings` из переменных окружения и файла
`.env` (`backend/app/core/config.py`). Источник истины — код; значения в таблицах
ниже — **дефолты кода**, если не указано иное. Примеры для Docker и локального
запуска лежат в [`backend/.env.example`](../../../backend/.env.example) и
[`backend/.env.local.example`](../../../backend/.env.local.example).

---

## 1. Как читаются настройки

- Имена переменных **регистронезависимы**: `LLM_MODEL` и `llm_model` — одно и то же.
- Переменные окружения имеют приоритет над `.env`.
- `.env` ищется в текущем рабочем каталоге (локально — `backend/.env`).
- Лишние переменные игнорируются (`extra="ignore"`).
- Пустые строки для опциональных строковых настроек трактуются как `None`
  (`MINERU_API_URL=`, `LLM_API_KEY=` и т.п.).
- Списки задаются JSON-массивом, например:
  `CORS_ORIGINS='["http://localhost:3000"]'`.
- Настройки загружаются один раз при импорте (`@lru_cache`), поэтому после
  изменения `.env` нужен перезапуск процесса.

---

## 2. Приложение и HTTP

| Переменная | Дефолт кода | Назначение |
| --- | --- | --- |
| `APP_NAME` | `Hackathon API` | имя приложения в `/health` и OpenAPI |
| `APP_VERSION` | `0.1.0` | версия приложения |
| `APP_ENV` | `local` | одно из `local`, `test`, `docker`, `production` |
| `DEBUG` | `false` | debug-режим FastAPI и SQL-логи SQLAlchemy |
| `LOG_LEVEL` | `INFO` | уровень root-логирования |
| `API_V1_PREFIX` | `/api/v1` | префикс версии API |
| `CORS_ORIGINS` | `["http://localhost:3000", "http://127.0.0.1:3000", "http://localhost:5173", "http://127.0.0.1:5173"]` | JSON-массив разрешённых origin'ов |
| `DATABASE_URL` | `sqlite+aiosqlite:///./app.db` | DSN async SQLAlchemy |
| `AUTO_CREATE_TABLES` | `true` | создавать таблицы при старте |

> **CORS и frontend.** Frontend работает на `http://localhost:3000`; этот origin
> уже включён в дефолт и `.env.example`. Для дополнительных доменов добавьте их
> в `CORS_ORIGINS`.

---

## 3. База знаний и MinerU

| Переменная | Дефолт кода | Ограничения | Назначение |
| --- | --- | --- | --- |
| `KNOWLEDGE_DIR` | `./knowledge` | путь | корень `external/` и `processed/` |
| `KNOWLEDGE_MAX_UPLOAD_BYTES` | `52428800` (50 MiB) | 1024 … 524 288 000 | максимальный размер загрузки |
| `KNOWLEDGE_CHUNK_SIZE` | `1200` | 200 … 8000 | размер чанка в символах |
| `KNOWLEDGE_CHUNK_OVERLAP` | `200` | 0 … 2000, **< chunk_size** | перекрытие чанков |
| `MINERU_API_URL` | `http://localhost:8001` | строка/пусто | MinerU V1 API; пусто → обработка `503` |
| `MINERU_API_KEY` | `None` | строка/пусто | Bearer-ключ MinerU |
| `MINERU_TIER` | `None` | строка/пусто | опциональный `tier` в задаче MinerU |
| `MINERU_TIMEOUT_SECONDS` | `900` | float | общий таймаут обработки |
| `MINERU_POLL_INTERVAL_SECONDS` | `2.0` | float | интервал polling |

Валидация при старте: `overlap < chunk_size`, иначе приложение не запустится с
`ValueError "KNOWLEDGE_CHUNK_OVERLAP must be smaller than KNOWLEDGE_CHUNK_SIZE"`.

`KNOWLEDGE_DIR` монтируется в Docker как `/app/knowledge`.

---

## 4. S3 (SeaweedFS)

| Переменная | Дефолт кода | Назначение |
| --- | --- | --- |
| `S3_ENABLED` | `false` | включает durable-хранилище |
| `S3_ENDPOINT_URL` | `http://localhost:8333` | S3 endpoint |
| `S3_ACCESS_KEY` | `None` | access key |
| `S3_SECRET_KEY` | `None` | secret key |
| `S3_BUCKET` | `corporate-rag` | bucket |
| `S3_REGION` | `us-east-1` | регион (SeaweedFS-friendly) |

Если `S3_ENABLED=true`, при старте обязательны `S3_ENDPOINT_URL`,
`S3_ACCESS_KEY`, `S3_SECRET_KEY`, `S3_BUCKET`; иначе `ValueError` с перечнем
недостающих настроек. Пустые строки считаются отсутствующими.

В Docker общие `S3_*` и `POSTGRES_*` приходят из `infra/.env`, а
`S3_ENABLED`/`S3_ENDPOINT_URL` — из `backend/.env`. При запуске модуля backend
отдельно нужно задать все переменные самому.

---

## 5. Retrieval и LLM (DeepSeek)

| Переменная | Дефолт кода | Ограничения | Назначение |
| --- | --- | --- | --- |
| `RAG_TOP_K` | `8` | 1 … 30 | фрагментов в контексте по умолчанию |
| `RAG_MAX_CHUNKS_PER_DOCUMENT` | `3` | 1 … 10 | лимит фрагментов одного документа |
| `RAG_MIN_SCORE` | `0.01` | ≥ 0 | минимальный BM25-score |
| `VECTOR_SEARCH_ENABLED` | `true` | bool | переключатель гибридной retrieval-стадии |
| `QDRANT_URL` | `http://localhost:6333` | строка/пусто | HTTP-эндпоинт Qdrant |
| `QDRANT_API_KEY` | `None` | строка/пусто | передаётся заголовком `api-key` |
| `QDRANT_COLLECTION` | `knowledge_chunks` | строка | коллекция с векторами чанков |
| `EMBEDDINGS_PROVIDER` | `auto` | auto/api/local/off | бэкенд эмбеддингов; `api` требует base URL + модель |
| `EMBEDDINGS_BASE_URL` | `None` | строка/пусто | OpenAI-совместимый embeddings-эндпоинт |
| `EMBEDDINGS_API_KEY` | `None` | строка/пусто | ключ провайдера эмбеддингов |
| `EMBEDDINGS_MODEL` | `None` | строка/пусто | имя модели эмбеддингов |
| `EMBEDDINGS_DIM` | `384` | 64 … 4096 | размерность локального hashing-эмбеддера |
| `EMBEDDINGS_TIMEOUT_SECONDS` | `30` | > 0 | таймаут запроса эмбеддингов |
| `RAG_RERANKER` | `heuristic` | none/heuristic/llm | реранкер слитого пула кандидатов |
| `RAG_RERANK_CANDIDATES` | `20` | 1 … 100 | размер пула, передаваемого реранкеру |
| `LLM_BASE_URL` | `None` | строка/пусто | OpenAI-compatible base URL |
| `LLM_API_KEY` | `None` | строка/пусто | ключ провайдера |
| `LLM_MODEL` | `None` | строка/пусто | имя модели |
| `LLM_TIMEOUT_SECONDS` | `60` | > 0 | таймаут запроса |
| `LLM_TEMPERATURE` | `0.1` | 0 … 2 | температура |
| `LLM_MAX_TOKENS` | `1200` | 128 … 8192 | максимум токенов ответа |

> **Расхождение документации и кода.** `backend/README.md` указывает дефолт
> `LLM_BASE_URL=https://api.deepseek.com/v1`, но в `config.py` дефолт — `None`.
> `backend/.env.example` и `.env.local.example` задают DeepSeek явно. Без `.env`
> `/ask` при наличии контекста вернёт `503 LLM is not configured`.

Для DeepSeek используется:

```text
LLM_BASE_URL=https://api.deepseek.com/v1
LLM_MODEL=deepseek-chat
```

Ключ `LLM_API_KEY` выдаётся отдельно и **не коммитится**.

---

## 6. Compose-переменные (не читаются `Settings` напрямую)

Эти переменные использует Docker Compose для подстановки в сервисы:

| Переменная | Где | Назначение |
| --- | --- | --- |
| `API_IMAGE` | `backend/.env` | имя образа API |
| `API_BIND` | `backend/.env` | адрес публикации API (`127.0.0.1`) |
| `API_PORT` | `backend/.env` | порт API на хосте (8000) |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | `infra/.env` | PostgreSQL и DSN API |
| `POSTGRES_IMAGE` | `infra/.env` | образ PostgreSQL |
| `SEAWEEDFS_IMAGE` | `infra/.env` | образ SeaweedFS |
| `S3_BIND` / `S3_PORT` | `infra/.env` | публикация S3 API |
| `S3_ACCESS_KEY` / `S3_SECRET_KEY` / `S3_BUCKET` / `S3_REGION` | `infra/.env` | общие S3-настройки |
| `QDRANT_IMAGE`, `QDRANT_BIND`, `QDRANT_HTTP_PORT`, `QDRANT_GRPC_PORT`, `QDRANT_API_KEY` | `infra/.env` | Qdrant (приложением не используется) |
| `MINERU_IMAGE`, `MINERU_BASE_IMAGE`, `MINERU_VERSION`, `MINERU_BIND`, `MINERU_PORT`, `MINERU_MODEL_SOURCE` | `infra/.env` | сборка/запуск MinerU |
| `FRONTEND_IMAGE`, `FRONTEND_BIND`, `FRONTEND_PORT` | `frontend/.env` | frontend |

Полная картина — в [infrastructure/compose.md](../infrastructure/compose.md).

---

## 7. Секреты

Секретами считаются как минимум:

- `LLM_API_KEY` — ключ DeepSeek;
- `MINERU_API_KEY` — если у MinerU включена авторизация;
- `S3_ACCESS_KEY`, `S3_SECRET_KEY`;
- `POSTGRES_PASSWORD`;
- `QDRANT_API_KEY`.

Правила:

1. Реальные значения — только в локальных `.env`, которые не коммитятся
   (`.env` и `.env.*` в `.gitignore`, кроме `*.example`).
2. В репозитории допустимы только пустые значения или dev-заглушки в
   `*.example`; перед shared-развёртыванием они меняются.
3. Секреты не логируются и не возвращаются API; тела ответов провайдеров не
   попадают в ошибки.
4. Для production используйте секрет-менеджер/CI-секреты, а не `.env` в git.

---

## 8. Валидация при старте: чек-лист

Приложение не запустится, если:

- `KNOWLEDGE_CHUNK_OVERLAP >= KNOWLEDGE_CHUNK_SIZE`;
- `S3_ENABLED=true` и не заданы endpoint/access/secret/bucket;
- значение `APP_ENV` не входит в `local|test|docker|production`;
- числовые значения выходят за границы (Pydantic `Field(ge/le)`);
- `KNOWLEDGE_MAX_UPLOAD_BYTES`, `RAG_*`, `LLM_*` вне диапазонов.

Проверка конфигурации без запуска приложения:

```powershell
cd backend
uv run python -c "from app.core.config import settings; print(settings.model_dump())"
```

Не запускайте эту команду с реальными секретами в общем логе: `model_dump()`
выведет и `LLM_API_KEY`, и S3-ключи.

---

## 9. Требует уточнения

- Значения по умолчанию для `LLM_*` в README и коде расходятся (см. §5).
- `MINERU_API_URL` по умолчанию непустой (`http://localhost:8001`), поэтому
  эндпоинты обработки не возвращают `503`, даже если MinerU не запущен; ошибка
  проявится позже как `failed` у документа.
- `CORS_ORIGINS` по умолчанию включает `http://localhost:3000` и dev-порт `5173`.
- `APP_VERSION` не задаётся в compose-файлах и остаётся `0.1.0`.

---

## Связанные документы

- [README.md](README.md)
- [api-contract.md](api-contract.md)
- [rag.md](rag.md)
- [../infrastructure/compose.md](../infrastructure/compose.md)
