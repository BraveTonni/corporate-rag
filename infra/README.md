# Infrastructure

Оркестрация, PostgreSQL и MinerU вынесены из `backend/` в эту папку.
Dockerfile API остаётся в `backend/`, потому что его build context — исходники backend.

```text
infra/
├── compose.yaml          # API + PostgreSQL + SeaweedFS S3 + Qdrant + MinerU
├── .env.example          # переменные Docker-окружения (без секретов)
├── mineru/
│   └── Dockerfile        # self-contained MinerU 4.x + модели
├── seaweedfs/
│   └── data/             # данные S3, не коммитятся
├── qdrant/
│   └── data/             # данные векторной БД, не коммитятся
└── db/
    ├── data/             # PGDATA (data/pgdata), создаётся Docker, не коммитится
    └── init/             # SQL-бутстрап PostgreSQL
```

## Быстрый старт

```powershell
cd infra
Copy-Item .env.example .env
docker compose up --build
```

API: <http://localhost:8000>, Swagger: <http://localhost:8000/docs>.
S3 endpoint SeaweedFS: <http://localhost:8333>; bucket и ключи задаются в `.env`.
Qdrant HTTP API: <http://localhost:6333>, gRPC: `localhost:6334`.

С MinerU (нужен NVIDIA GPU и NVIDIA Container Toolkit):

```powershell
docker compose --profile mineru up --build
```

Первый запуск `mineru` — это сборка большого образа: официальная база vLLM,
MinerU 4.x и скачивание моделей. Нужны свободное место, интернет и GPU.
Без профиля `mineru` API, база и загрузка документов работают, но новые
документы не будут обработаны.

## База данных

PostgreSQL хранит данные в `infra/db/data/pgdata/` (bind mount). Каталог исключён
из git. Схема приложения создаётся при старте API (`AUTO_CREATE_TABLES=true`),
SQL-бутстрап лежит в `infra/db/init/`.

```powershell
# Остановить
docker compose down

# Полностью удалить данные PostgreSQL (необратимо)
docker compose down
Remove-Item -Recurse -Force .\db\data\pgdata
```

Резервная копия:

```powershell
docker compose exec -T db pg_dump -U postgres -d hackathon > db\backup.sql
```

Если в `.env` изменены `POSTGRES_USER`/`POSTGRES_DB`, подставьте их в команду.

## S3 и SeaweedFS

SeaweedFS запускается как обычный сервис `seaweedfs` и предоставляет S3 API на
порту 8333. `weed mini` при старте создаёт bucket `S3_BUCKET` и использует
`S3_ACCESS_KEY`/`S3_SECRET_KEY` из `.env`. Данные лежат в
`infra/seaweedfs/data/` (не коммитятся).

API использует S3 как durable-хранилище исходников и архивов MinerU:

```text
external/<enterprise>/<hash>_<file>     # исходные документы
processed/<document_id>/mineru.zip      # архив результатов MinerU
```

Локальный `backend/knowledge` остаётся рабочим кэшем: если исходник пропал
локально, backend восстанавливает его из S3 перед обработкой. Для локального
запуска без Docker S3 выключен (`S3_ENABLED=false`); в compose он включён.

## Qdrant

Qdrant запускается сервисом `qdrant` с образом `QDRANT_IMAGE`:

- HTTP API: `http://localhost:6333`, gRPC: `localhost:6334`;
- API key: `QDRANT_API_KEY` из `.env`;
- данные: `infra/qdrant/data/` (не коммитятся).

Сервис пока не подключён к backend: он добавлен в инфраструктуру как хранилище
векторных представлений для следующего этапа RAG (семантический поиск/reranking).
Для прямого доступа из контейнеров API используйте `http://qdrant:6333`.

## MinerU

`infra/mineru/Dockerfile` собирает образ из официального `vllm/vllm-openai` и
пакета `mineru[torch]` с уже скачанными моделями. Compose собирает его при
`--profile mineru --build`, поэтому отдельный ручной build не обязателен.

Можно заменить образ на заранее собранный:

```powershell
$env:MINERU_IMAGE = "registry.example/mineru:4.4.3"
docker compose --profile mineru up
```

Для внешнего MinerU API уберите профиль `mineru` и переопределите `MINERU_API_URL`
в `environment` сервиса `api` в `compose.yaml`.

## DeepSeek

RAG использует DeepSeek через OpenAI-compatible API:

```dotenv
LLM_BASE_URL=https://api.deepseek.com/v1
LLM_MODEL=deepseek-chat
LLM_API_KEY=
```

`LLM_API_KEY` выдаётся отдельно и указывается только в `infra/.env` (или в
`backend/.env` для локального запуска). В git ключ не попадает.

## Переменные

Compose не содержит fallback-значений для настроек: все переменные
(`COMPOSE_PROJECT_NAME`, образы, порты, БД, S3, MinerU, DeepSeek, RAG) описаны в
`.env.example`. Скопируйте `.env.example` в `.env`; файл `.env` не коммитится.
Секреты LLM (`LLM_API_KEY`), ключи S3 и пароль PostgreSQL задаются только в
окружении. Смените `POSTGRES_PASSWORD` и `S3_SECRET_KEY` перед shared-развёртыванием.
