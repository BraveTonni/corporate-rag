# Infrastructure

Модуль инфраструктуры: PostgreSQL, SeaweedFS S3, Qdrant и MinerU. Он включается
корневым [`compose.yaml`](../compose.yaml) вместе с API из `backend/`.

```text
infra/
├── compose.yaml          # только инфраструктурные сервисы
├── .env.example          # образы, порты, БД, S3, Qdrant, MinerU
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

## Запуск

Весь стек запускается из корня репозитория:

```powershell
Copy-Item infra/.env.example infra/.env
Copy-Item backend/.env.example backend/.env
docker compose up --build
```

Только инфраструктура:

```powershell
cd infra
Copy-Item .env.example .env
docker compose up -d
```

С MinerU (нужен NVIDIA GPU и NVIDIA Container Toolkit):

```powershell
docker compose --profile mineru up --build
```

Первый запуск `mineru` — сборка большого образа: официальная база vLLM,
MinerU 4.x и скачивание моделей. Нужны свободное место, интернет и GPU.

## Порты

- PostgreSQL — только внутри compose-сети;
- SeaweedFS S3 — <http://localhost:8333>;
- Qdrant HTTP — <http://localhost:6333>, gRPC — `localhost:6334`;
- MinerU — `localhost:8001` снаружи, `http://mineru:8000` внутри;
- API — <http://localhost:8000> (модуль `backend/`).

## База данных

PostgreSQL хранит данные в `infra/db/data/pgdata/` (bind mount). Каталог исключён
из git. Схема приложения создаётся при старте API (`AUTO_CREATE_TABLES=true`),
SQL-бутстрап лежит в `infra/db/init/`.

```powershell
docker compose down
Remove-Item -Recurse -Force .\db\data\pgdata   # необратимо
```

Резервная копия из каталога `infra/`:

```powershell
docker compose exec -T db pg_dump -U postgres -d hackathon > db\backup.sql
```

Если в `.env` изменены `POSTGRES_USER`/`POSTGRES_DB`, подставьте их в команду.

## S3 и SeaweedFS

SeaweedFS предоставляет S3 API на порту 8333. `weed mini` при старте создаёт
bucket `S3_BUCKET` и использует `S3_ACCESS_KEY`/`S3_SECRET_KEY` из `.env`.
Данные лежат в `infra/seaweedfs/data/`.

Backend использует S3 для durable-копий:

```text
external/<enterprise>/<hash>_<file>     # исходные документы
processed/<document_id>/mineru.zip      # архив результатов MinerU
```

`S3_ENABLED` и `S3_ENDPOINT_URL` задаются в `backend/.env`; общие ключи и bucket —
в `infra/.env`.

## Qdrant

Qdrant запускается сервисом `qdrant`:

- HTTP API: `http://localhost:6333`, gRPC: `localhost:6334`;
- API key: `QDRANT_API_KEY` из `.env`;
- данные: `infra/qdrant/data/`.

Сервис пока не подключён к backend: это задел для семантического поиска и
reranking. Из контейнеров API адрес будет `http://qdrant:6333`.

## MinerU

[`mineru/Dockerfile`](mineru/Dockerfile) собирает образ из `vllm/vllm-openai` и
`mineru[torch]` с уже скачанными моделями. Compose собирает его при
`--profile mineru --build`; готовый образ можно передать через `MINERU_IMAGE`.

Для внешнего MinerU API не включайте профиль и задайте `MINERU_API_URL` в
`backend/.env`.

## Переменные

`infra/.env.example` содержит только инфраструктурные настройки: образы, порты,
PostgreSQL, S3, Qdrant, MinerU. API-настройки, DeepSeek и RAG лежат в
`backend/.env.example`. Корневой Compose подключает оба файла. Секреты
(`POSTGRES_PASSWORD`, `S3_SECRET_KEY`, `QDRANT_API_KEY`) не коммитятся.
