# Docker Compose

Стек собирается модульно: корневой `compose.yaml` подключает три независимых
модуля через `include`, каждый модуль имеет свой compose-файл и `.env.example`.
Такой же набор файлов проверяет CI (`docker compose config`).

```text
compose.yaml                  # корневой оркестратор (include)
├── infra/compose.yaml        # PostgreSQL, SeaweedFS, Qdrant, MinerU
├── backend/compose.yaml      # FastAPI API
└── frontend/compose.yaml     # Next.js web
```

---

## 1. Корневой `compose.yaml`

```yaml
name: corporate-rag
include:
  - path: infra/compose.yaml
    project_directory: infra
    env_file: [infra/.env]
  - path: backend/compose.yaml
    project_directory: backend
    env_file: [infra/.env, backend/.env]
  - path: frontend/compose.yaml
    project_directory: frontend
    env_file: [frontend/.env]
```

Следствия:

- один проект `corporate-rag`, общая сеть и общий namespace сервисов;
- сервисы `api`, `web` видят `db`, `seaweedfs`, `qdrant`, `mineru` по именам;
- `backend/compose.yaml` подставляет `POSTGRES_*` и `S3_*` из `infra/.env`,
  поэтому root-запуску нужны **все три** env-файла;
- модульные compose можно запускать отдельно, но тогда переменные нужно задать
  в локальном `.env` модуля (см. caveats).

Требуется Docker Compose с поддержкой `include` (современный Compose v2).

---

## 2. Сервисы

```mermaid
flowchart TB
    subgraph Compose["project corporate-rag"]
        DB["db<br/>PostgreSQL 17"]
        SW["seaweedfs<br/>S3 :8333"]
        QD["qdrant<br/>:6333/:6334"]
        MU["mineru<br/>:8000 (profile)"]
        API["api<br/>:8000"]
        WEB["web<br/>:3000"]
    end
    API -->|depends healthy| DB
    API -->|depends healthy| SW
    API -->|HTTP + GPU profile| MU
    API -.->|не подключён| QD
    WEB -.->|пока mock| API
```

### 2.1 `infra` — `db`, `seaweedfs`, `qdrant`, `mineru`

| Сервис | Образ/сборка | Порты | Том | Healthcheck |
| --- | --- | --- | --- | --- |
| `db` | `${POSTGRES_IMAGE}` (пример: `postgres:17-alpine`) | не публикуется | `./db/data/pgdata:/var/lib/postgresql/data`, `./db/init:/docker-entrypoint-initdb.d:ro` | `psql -U $POSTGRES_USER -d $POSTGRES_DB -tAc 'select 1'`, 5/5/10 |
| `seaweedfs` | `${SEAWEEDFS_IMAGE}`, `weed mini -dir=/data` | `${S3_BIND}:${S3_PORT}:8333` | `./seaweedfs/data:/data` | `nc -z 127.0.0.1 8333`, 5/3/20, start 10 |
| `qdrant` | `${QDRANT_IMAGE}` | `${QDRANT_BIND}:${QDRANT_HTTP_PORT}:6333`, `...:${QDRANT_GRPC_PORT}:6334` | `./qdrant/data:/qdrant/storage` | TCP `/dev/tcp/127.0.0.1/6333`, 5/3/20, start 10 |
| `mineru` | build `./mineru` (`MINERU_VERSION`, `MINERU_BASE_IMAGE`) | `${MINERU_BIND}:${MINERU_PORT}:8000` | нет | `curl /v1/health`, 15/5/20, start 120; профиль `mineru`; GPU reservation |

`mineru` включается только профилем:

```powershell
docker compose --profile mineru up --build
```

Ему нужны NVIDIA GPU и NVIDIA Container Toolkit; заданы `shm_size: 32gb`,
`ipc: host`, `ulimits` под модели.

### 2.2 `backend` — `api`

| Параметр | Значение |
| --- | --- |
| build | `backend/Dockerfile` |
| image | `${API_IMAGE}` (`pull_policy: build` — образ только локальный) |
| порт | `${API_BIND}:${API_PORT}:8000` |
| env | `APP_ENV`, `DEBUG`, `DATABASE_URL` (собирается из `POSTGRES_*`), `AUTO_CREATE_TABLES`, `CORS_ORIGINS`, `KNOWLEDGE_*`, `S3_*`, `MINERU_*`, `RAG_*`, `LLM_*` |
| volume | `./knowledge:/app/knowledge` |
| depends | `db: service_healthy`, `seaweedfs: service_healthy` |
| healthcheck | `python -c "urllib.request.urlopen('http://127.0.0.1:8000/health')"`, 10/5/5, start 10 |
| restart | `unless-stopped` |

API **не** зависит от `mineru` и `qdrant`: приложение стартует без них. Если
MinerU не запущен, обработка документа упадёт позже, а не при старте.

### 2.3 `frontend` — `web`, `dev`, `prod`

| Сервис | Профиль | Build target | Порт | Особенности |
| --- | --- | --- | --- | --- |
| `web` | — (всегда) | `prod` | `${FRONTEND_BIND}:${FRONTEND_PORT}:3000` | production-образ |
| `dev` | `dev` | `dev` | тот же порт | bind mount `.:/app`, анонимные `node_modules`/`.next`, `WATCHPACK_POLLING=true` |
| `prod` | `prod` | `prod` | тот же порт | явный prod-профиль |

```powershell
docker compose up --build                       # web (prod target)
docker compose --profile dev up --build         # hot reload
docker compose --profile prod up --build        # prod-профиль
```

> `web` не имеет профиля, а `dev`/`prod` используют тот же порт 3000. При
> активированном профиле `web` и профильный сервис могут конфликтовать за порт.
> Для локальной разработки надёжнее `npm run dev` в `frontend/`. Это требует
> проверки при доработке compose.

---

## 3. Env-файлы

| Файл | Шаблон | Что задаёт |
| --- | --- | --- |
| `infra/.env` | [`infra/.env.example`](../../infra/.env.example) | образы, порты, PostgreSQL, S3, Qdrant, MinerU |
| `backend/.env` | [`backend/.env.example`](../../backend/.env.example) | API, DeepSeek, RAG, MinerU, S3 feature flag |
| `backend/.env.local` | [`backend/.env.local.example`](../../backend/.env.local.example) | локальный uvicorn без Docker |
| `frontend/.env` | [`frontend/.env.example`](../../frontend/.env.example) | образ, bind и порт frontend |

Root-оркестратор читает все три. `backend/.env.example` **не содержит**
`POSTGRES_*` и ключей S3 — они приходят из `infra/.env` при root-запуске.

Подготовка:

```powershell
Copy-Item infra/.env.example infra/.env
Copy-Item backend/.env.example backend/.env
Copy-Item frontend/.env.example frontend/.env
# заполнить LLM_API_KEY в backend/.env
```

`.env` не коммитятся. Реальные секреты — только локально/в секрет-менеджере;
см. [../backend/configuration.md](../backend/configuration.md).

---

## 4. Порты по умолчанию

| Сервис | Хост | Контейнер | Переменные |
| --- | --- | --- | --- |
| API | `127.0.0.1:8000` | `8000` | `API_BIND`, `API_PORT` |
| Frontend | `127.0.0.1:3000` | `3000` | `FRONTEND_BIND`, `FRONTEND_PORT` |
| SeaweedFS S3 | `127.0.0.1:8333` | `8333` | `S3_BIND`, `S3_PORT` |
| Qdrant HTTP | `127.0.0.1:6333` | `6333` | `QDRANT_BIND`, `QDRANT_HTTP_PORT` |
| Qdrant gRPC | `127.0.0.1:6334` | `6334` | `QDRANT_BIND`, `QDRANT_GRPC_PORT` |
| MinerU | `127.0.0.1:8001` | `8000` | `MINERU_BIND`, `MINERU_PORT` |
| PostgreSQL | не публикуется | `5432` | только внутри сети |

Для доступа из сети меняйте `*_BIND` на `0.0.0.0` осознанно: сервисы не имеют
аутентификации (кроме S3/Qdrant ключей), API открыт без auth.

---

## 5. Запуск и остановка

Один скрипт из корня репозитория создаёт недостающие env-файлы из шаблонов и
запускает `docker compose up --build`:

```powershell
.\scripts\up.ps1
```

```sh
sh scripts/up.sh
```

Эквивалентные явные команды:

```powershell
# весь стек (без MinerU)
docker compose up --build

# с MinerU (GPU)
docker compose --profile mineru up --build

# только инфраструктура
cd infra
Copy-Item .env.example .env
docker compose up -d

# остановить
docker compose down

# остановить и убрать контейнеры (bind-данные остаются)
docker compose down -v
```

Проверка конфигурации без запуска (как в CI):

```powershell
Copy-Item infra/.env.example infra/.env -Force
Copy-Item backend/.env.example backend/.env -Force
Copy-Item frontend/.env.example frontend/.env -Force
docker compose -f compose.yaml config > $null
docker compose -f compose.yaml --profile mineru config > $null
```

---

## 6. Данные и тома

| Данные | Путь на хосте | Комментарий |
| --- | --- | --- |
| PostgreSQL | `infra/db/data/pgdata/` | bind mount; удаление необратимо |
| SeaweedFS | `infra/seaweedfs/data/` | S3-объекты |
| Qdrant | `infra/qdrant/data/` | приложением не используется |
| Knowledge | `backend/knowledge/external`, `backend/knowledge/processed` | bind mount в `/app/knowledge` |

`docker compose down -v` не удаляет bind-данные; удалять их нужно вручную и
осознанно. Backup/reset — в
[../infrastructure/operations.md](operations.md).

---

## 7. Caveats

1. **Три env-файла обязательны для root-запуска.** Без `backend/.env` или
   `frontend/.env` compose не сможет подставить переменные; скрипты
   `scripts/up.ps1` и `scripts/up.sh` создают их из шаблонов автоматически.
2. **Модульный запуск backend отдельно** требует `POSTGRES_*` и `S3_*` в
   `backend/.env`: compose-модуль ссылается на них, хотя шаблон их не содержит.
3. **MinerU не входит в depends_on.** API стартует без него; ошибка обработки
   проявится как `failed` у документа.
4. **Frontend-профили делят порт 3000** — возможен конфликт `web` + `dev`.
5. **Qdrant запускается, но не подключён** к backend; это задел.
6. **Docs-only изменения не запускают CI**: path-фильтры workflow не включают
   `docs/**`; см. [../ci-cd.md](../ci-cd.md).
7. **Локальные теги не тянутся из реестра.** `api`, `web`/`prod` и `mineru`
   собираются под тегами `${API_IMAGE}`, `${FRONTEND_IMAGE}`, `${MINERU_IMAGE}`
   (по умолчанию `*:local`). У этих сервисов задан `pull_policy: build`, иначе
   Compose сначала пробует скачать образ из Docker Hub и пишет
   `pull access denied ... repository does not exist` перед сборкой.
8. **Версии образов** берутся из `infra/.env` (`POSTGRES_IMAGE`,
   `SEAWEEDFS_IMAGE`, `QDRANT_IMAGE`, `MINERU_*`) и обновляются Dependabot.

---

## Связанные документы

- [services.md](services.md)
- [operations.md](operations.md)
- [../backend/configuration.md](../backend/configuration.md)
- [../ci-cd.md](../ci-cd.md)
