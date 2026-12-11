[English](../../en/infrastructure/services.md) | Русский

# Сервисы инфраструктуры

Инфраструктурный модуль [`infra/compose.yaml`](../../../infra/compose.yaml)
поднимает PostgreSQL, SeaweedFS (S3), Qdrant и MinerU. API и frontend — это
сервисы приложений (`backend/`, `frontend/`), они описаны в
[compose.md](compose.md).

| Сервис | Роль | Используется backend |
| --- | --- | --- |
| `db` (PostgreSQL) | документы и чанки | ✅ обязательно |
| `seaweedfs` | S3-compatible durable-хранилище | ✅ при `S3_ENABLED=true` |
| `qdrant` | векторная БД (задел) | ⛔ нет |
| `mineru` | парсинг документов | ✅ для обработки |

---

## 1. PostgreSQL (`db`)

| Параметр | Значение |
| --- | --- |
| Образ | `${POSTGRES_IMAGE}`, в примере `postgres:17-alpine` |
| Порт | не публикуется на хост; доступен внутри сети как `db:5432` |
| Данные | `infra/db/data/pgdata:/var/lib/postgresql/data` |
| Init | `infra/db/init:/docker-entrypoint-initdb.d:ro` |
| Healthcheck | `psql -U $POSTGRES_USER -d $POSTGRES_DB -tAc 'select 1'`, interval 5 s, timeout 5 s, retries 10 |
| Restart | `unless-stopped` |

Переменные: `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` (из
`infra/.env`). API получает DSN:

```text
postgresql+asyncpg://${POSTGRES_USER}:${POSTGRES_PASSWORD}@db:5432/${POSTGRES_DB}
```

### 1.1 Схема

- Таблицы `knowledge_documents` и `knowledge_chunks` создаёт сам backend при
  старте (`AUTO_CREATE_TABLES=true`, `Base.metadata.create_all`).
- `infra/db/init/001_bootstrap.sql` выполняется официальным entrypoint только
  при **первой** инициализации пустого кластера; сейчас файл содержит только
  комментарии-заготовку.
- Alembic/миграций нет. Для production нужен переход на миграции.

Подробнее о таблицах: [../backend/data-model.md](../backend/data-model.md).

### 1.2 Backup и reset

Из каталога `infra/`:

```powershell
# дамп
docker compose exec -T db pg_dump -U postgres -d hackathon > db\backup.sql

# остановка и удаление данных (необратимо!)
docker compose down
Remove-Item -Recurse -Force .\db\data\pgdata
docker compose up --build
```

Если в `.env` изменены `POSTGRES_USER`/`POSTGRES_DB`, подставьте их в команду.
Подробнее: [operations.md](operations.md).

---

## 2. SeaweedFS (`seaweedfs`)

| Параметр | Значение |
| --- | --- |
| Образ | `${SEAWEEDFS_IMAGE}`, в примере `chrislusf/seaweedfs:4.57` |
| Команда | `weed mini -dir=/data` |
| S3 API | `${S3_BIND}:${S3_PORT}:8333` (по умолчанию `127.0.0.1:8333`) |
| Внутри сети | `http://seaweedfs:8333` |
| Данные | `infra/seaweedfs/data:/data` |
| Healthcheck | TCP `nc -z 127.0.0.1 8333`, interval 5 s, retries 20 |
| Restart | `unless-stopped` |

Переменные: `S3_ACCESS_KEY`, `S3_SECRET_KEY`, `S3_BUCKET`, `S3_REGION`
(`infra/.env`); в контейнер передаются как `AWS_ACCESS_KEY_ID`,
`AWS_SECRET_ACCESS_KEY`, `S3_BUCKET`.

### 2.1 Что хранится

```text
bucket: corporate-rag (S3_BUCKET)
├── external/<enterprise>/<sha256>_<file>     # исходные документы
└── processed/<document_id>/mineru.zip        # архив результата MinerU
```

- S3-ключ исходника совпадает с `source_path` документа.
- Bucket: backend при старте вызывает `ensure_bucket` (head → create при
  отсутствии). `infra/README.md` также утверждает, что `weed mini` создаёт
  bucket по `S3_BUCKET`; это не проверено в рамках документации, но
  `ensure_bucket` покрывает сценарий.
- Клиент: boto3, path-style addressing, подпись `s3v4`, 3 retry.

### 2.2 Поведение при ошибках

| Операция | При ошибке S3 |
| --- | --- |
| upload (`POST /documents`) | `502 upstream_error` — документ не создаётся |
| обработка (архив MinerU) | warning в лог, документ всё равно `processed` |
| sync (зеркалирование) | warning, файл регистрируется |
| delete (`delete_prefix`) | warning, HTTP `204` всё равно |
| старт приложения | `ensure_bucket` может упасть — приложение не стартует |

`S3_ENABLED=false` (локальный сценарий) полностью отключает S3-операции;
локальный `knowledge/` остаётся единственным хранилищем.

---

## 3. Qdrant (`qdrant`)

| Параметр | Значение |
| --- | --- |
| Образ | `${QDRANT_IMAGE}`, в примере `qdrant/qdrant:v1.20.3` |
| HTTP API | `${QDRANT_BIND}:${QDRANT_HTTP_PORT}:6333` (по умолчанию `127.0.0.1:6333`) |
| gRPC | `${QDRANT_BIND}:${QDRANT_GRPC_PORT}:6334` |
| API key | `QDRANT__SERVICE__API_KEY=${QDRANT_API_KEY}` |
| Данные | `infra/qdrant/data:/qdrant/storage` |
| Healthcheck | TCP `/dev/tcp/127.0.0.1/6333`, interval 5 s, retries 20 |
| Restart | `unless-stopped` |

**Статус: 🧪 инфраструктура, не интегрировано.**

- Backend не импортирует Qdrant-клиент и не делает запросов к нему.
- Коллекции не создаются, эмбеддинги не считаются, векторного поиска и rerank
  нет.
- Поиск полностью лексический (BM25 в памяти); см. [../backend/rag.md](../backend/rag.md).
- Qdrant — задел под dense-поиск/rerank. Из контейнеров API адрес будет
  `http://qdrant:6333`, ключ — `QDRANT_API_KEY`.

Данные Qdrant сейчас не нужны для работы системы; том можно очищать без потери
функциональности (но это уничтожит будущие коллекции, если они появятся).

---

## 4. MinerU (`mineru`)

| Параметр | Значение |
| --- | --- |
| Сборка | [`infra/mineru/Dockerfile`](../../../infra/mineru/Dockerfile), база `${MINERU_BASE_IMAGE}` (в примере `vllm/vllm-openai:v0.30.0`), `mineru[torch]==${MINERU_VERSION}` (в примере `4.4.3`) |
| Профиль | `mineru` — без профиля сервис не запускается |
| Порт | `${MINERU_BIND}:${MINERU_PORT}:8000` (по умолчанию `127.0.0.1:8001` → контейнер `8000`) |
| Внутри сети | `http://mineru:8000` |
| Команда | `mineru-kit api-server --host 0.0.0.0 --port 8000` |
| Healthcheck | `curl -f http://localhost:8000/v1/health`, interval 15 s, timeout 5 s, retries 20, start 120 s |
| GPU | reservation NVIDIA, `count: all`, capability `gpu` |
| Прочее | `shm_size: 32gb`, `ipc: host`, `ulimits` memlock/stack |
| Restart | `unless-stopped` |

### 4.1 Образ

- Self-contained: модели MinerU скачиваются **на этапе сборки**
  (`mineru-kit models download --tier standard --small-backend torch
  --vlm-engine vllm`), поэтому в рантайме веса из сети не тянутся.
- `MINERU_MODEL_SMALL_BACKEND=torch`, `MINERU_MODEL_VLM_ENGINE=vllm`,
  `MINERU_MODEL_SOURCE=local`.
- Первый build большой (vLLM + модели), требует интернета и места на диске.
  Готовый образ можно передать через `MINERU_IMAGE`.
- Для GPU нужны NVIDIA Container Toolkit и `--profile mineru`.

### 4.2 Взаимодействие с backend

- Backend использует MinerU V1 Tasks API: `POST /v1/tasks`,
  `PUT` pre-signed upload, `GET /v1/tasks/{id}`, `GET result_url` (ZIP).
- `MINERU_API_URL` в Docker — `http://mineru:8000`; локально/снаружи —
  `http://localhost:8001`.
- Если MinerU не запущен, API всё равно стартует; обработка документа
  завершится `failed`, а не падением сервиса.
- Альтернатива: внешний MinerU API — не включайте профиль, задайте
  `MINERU_API_URL` на доступный адрес; `MINERU_API_KEY` — если включена
  авторизация.

### 4.3 Ограничения

- Нужен GPU; на машине без GPU используйте внешний MinerU или готовый образ,
  собранный на GPU-хосте.
- API зависит от версии MinerU; backend устойчив к нескольким форматам вывода,
  но контракт V1 Tasks API проверялся на образе `4.4.3`.
- `MINERU_TIER` опционален и передаётся в задачу как `tier`.

---

## 5. Сервисы приложения (для полноты)

| Сервис | Где | Роль |
| --- | --- | --- |
| `api` | `backend/compose.yaml` | FastAPI, порт 8000, healthcheck `/health`, volume `backend/knowledge` |
| `web` | `frontend/compose.yaml` | Next.js production-образ, порт 3000, healthcheck из Dockerfile |

Подробности — [compose.md](compose.md).

---

## 6. Общие правила эксплуатации

- Все сервисы имеют healthcheck; `api` ждёт `db` и `seaweedfs` по
  `service_healthy`, но не ждёт `mineru`/`qdrant`.
- `restart: unless-stopped` у всех сервисов.
- Bind-адреса по умолчанию `127.0.0.1`: наружу ничего не опубликовано, пока
  `*_BIND` не изменён.
- Логи: `docker compose logs -f <service>`.
- Секреты — только в `.env`; не коммитятся; см.
  [../backend/configuration.md](../backend/configuration.md).

---

## 7. Требует уточнения

- Утверждение `infra/README.md`, что `weed mini` сам создаёт bucket
  `S3_BUCKET`, не проверялось; в коде backend bucket создаётся через
  `ensure_bucket` — на это можно полагаться.
- Точная версия MinerU и совместимость с форматом `structured_content.json`
  зависит от образа; в примере зафиксирован `4.4.3`.
- Qdrant не используется; когда появится интеграция, потребуется описать
  коллекции, размерность эмбеддингов и модель.
- GPU-требования (объём VRAM) не измерялись; `shm_size: 32gb` — настройка
  примера.

---

## Связанные документы

- [compose.md](compose.md)
- [operations.md](operations.md)
- [../backend/rag.md](../backend/rag.md)
- [../backend/data-model.md](../backend/data-model.md)
